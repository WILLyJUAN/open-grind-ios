use std::ffi::{c_char, CStr, CString};
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::{Mutex, OnceLock};
use std::time::Duration;
use base64::{engine::general_purpose::STANDARD, Engine as _};
use serde_json::Value;
use tokio::sync::oneshot;
use crate::api::rest::{encode_response, RawResponse};
use crate::error::AppError;
use crate::state::AppState;
use crate::upload::file::{signed_in_as, unless_session_changes, Race};

const MAX_BYTES: usize = 4 * 1024 * 1024;
type VoiceReply = extern "C" fn(u64, *const c_char);
type VoiceFunction = unsafe extern "C" fn(*const c_char, u64, VoiceReply);
type Pending = (u64, oneshot::Sender<Result<Value, &'static str>>);
static NATIVE: OnceLock<VoiceFunction> = OnceLock::new();
static CURRENT: Mutex<Option<Pending>> = Mutex::new(None);
static SERIAL: tokio::sync::Mutex<()> = tokio::sync::Mutex::const_new(());
static NEXT: AtomicU64 = AtomicU64::new(1);

#[no_mangle]
pub extern "C" fn og_register_voice_tools(function: VoiceFunction) {
    let _ = NATIVE.set(function);
}

fn take(id: u64) -> Option<oneshot::Sender<Result<Value, &'static str>>> {
    let mut slot = CURRENT.lock().ok()?;
    if slot.as_ref()?.0 == id {
        slot.take().map(|(_, tx)| tx)
    } else {
        None
    }
}

extern "C" fn voice_reply(id: u64, response: *const c_char) {
    if let Some(tx) = take(id) {
        let value = if response.is_null() {
            Err("unavailable")
        } else {
            serde_json::from_slice(unsafe { CStr::from_ptr(response) }.to_bytes())
                .map_err(|_| "unavailable")
        };
        let _ = tx.send(value);
    }
}

#[tauri::command]
pub async fn voice_tool(action: String, payload: Value) -> Result<Value, &'static str> {
    if !matches!(action.as_str(), "start" | "level" | "stop" | "cancel" | "transcribe" | "theme" | "power") {
        return Err("invalid");
    }
    let json = serde_json::to_vec(&serde_json::json!({ "action": action, "payload": payload }))
        .map_err(|_| "invalid")?;
    if json.len() > 6 * 1024 * 1024 { return Err("invalid"); }
    let input = CString::new(json).map_err(|_| "invalid")?;
    let native = NATIVE.get().ok_or("unavailable")?;
    let _guard = SERIAL.lock().await;
    let id = NEXT.fetch_add(1, Ordering::Relaxed);
    let (tx, rx) = oneshot::channel();
    *CURRENT.lock().map_err(|_| "unavailable")? = Some((id, tx));
    unsafe { native(input.as_ptr(), id, voice_reply) };
    let result = tokio::time::timeout(Duration::from_secs(75), rx).await;
    let _ = take(id);
    match result {
        Ok(Ok(value)) => value,
        _ => Err("unavailable"),
    }
}

fn invalid_audio() -> AppError {
    AppError::Api { code: 400, message: "Invalid voice recording".into() }
}

#[tauri::command]
pub async fn upload_voice_message(
    state: tauri::State<'_, AppState>,
    data: String,
    duration_ms: u32,
    profile_id: String,
) -> Result<String, AppError> {
    // Native AAC-in-MP4 recording only; no arbitrary path, MIME or upload endpoint.
    if data.len() > 6 * 1024 * 1024 || duration_ms == 0 || duration_ms > 60_000 {
        return Err(invalid_audio());
    }
    let bytes = STANDARD.decode(data).map_err(|_| invalid_audio())?;
    if bytes.len() < 16 || bytes.len() > MAX_BYTES || bytes.get(4..8) != Some(b"ftyp".as_slice()) {
        return Err(invalid_audio());
    }
    let client = state.client()?;
    let mut sessions = client.session_receiver();
    if !signed_in_as(&sessions.borrow(), &profile_id) {
        return Err(AppError::SessionCleared);
    }
    let path = format!("/v5/chat/media/upload?takenOnGrindr=false&length={duration_ms}");
    let request = client.request(grindr::Method::POST, &path).bytes("audio/mp4", bytes);
    let raw = unless_session_changes(Race {
        sessions: &mut sessions,
        profile_id: &profile_id,
        send: request.send(),
    }).await?.map_err(|e| AppError::from_client_error(e, client))?;
    encode_response(&RawResponse { status: raw.status, body: raw.body })
}
