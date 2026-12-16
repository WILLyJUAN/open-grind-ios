use std::ffi::{c_char, CStr, CString};
use std::sync::atomic::{AtomicU64, Ordering};
use std::sync::Mutex;
use std::time::Duration;
use tokio::sync::oneshot;

type ResultText = Result<Vec<String>, &'static str>;
type Pending = (u64, oneshot::Sender<ResultText>);
static CURRENT: Mutex<Option<Pending>> = Mutex::new(None);
static SERIAL: tokio::sync::Mutex<()> = tokio::sync::Mutex::const_new(());
static NEXT: AtomicU64 = AtomicU64::new(1);

type Reply = extern "C" fn(u64, *const c_char);
type Translate = unsafe extern "C" fn(*const c_char, u8, u64, Reply);
static TRANSLATE: std::sync::OnceLock<Translate> = std::sync::OnceLock::new();

// Xcode supplies the Swift implementation at app startup. This keeps the
// standalone Rust library independent of symbols in the final executable.
#[no_mangle]
pub extern "C" fn og_register_chat_translation(function: Translate) {
    let _ = TRANSLATE.set(function);
}

// A late callback (e.g. returning from the download sheet) must never
// complete a newer request. No Rust pointers escape into an async task.
fn take(id: u64) -> Option<oneshot::Sender<ResultText>> {
    let mut slot = CURRENT.lock().ok()?;
    if slot.as_ref()?.0 == id {
        return slot.take().map(|(_, tx)| tx);
    }
    None
}

extern "C" fn reply(id: u64, response: *const c_char) {
    let Some(tx) = take(id) else { return };
    let result = if response.is_null() {
        Err("unavailable")
    } else {
        // SAFETY: Swift keeps the buffer live throughout this callback.
        let bytes = unsafe { CStr::from_ptr(response) }.to_bytes();
        if bytes == b"unsupported" {
            Err("unsupported")
        } else {
            serde_json::from_slice(bytes).map_err(|_| "unavailable")
        }
    };
    let _ = tx.send(result);
}

#[tauri::command]
pub async fn translate_chat(texts: Vec<String>, source: String) -> ResultText {
    if texts.is_empty() || texts.len() > 12 || texts.iter().any(|t| t.is_empty() || t.len() > 32768)
    {
        return Err("invalid");
    }
    let mode = match source.as_str() {
        "es" => 0,
        "ru" => 1,
        "en" => 2,
        "auto" if texts.len() == 1 => 3,
        _ => return Err("invalid"),
    };
    let translate = TRANSLATE.get().ok_or("unavailable")?;
    let json = serde_json::to_vec(&texts).map_err(|_| "invalid")?;
    let payload = CString::new(json).map_err(|_| "invalid")?;
    let _guard = SERIAL.lock().await;
    let id = NEXT.fetch_add(1, Ordering::Relaxed);
    let (tx, rx) = oneshot::channel();
    *CURRENT.lock().map_err(|_| "unavailable")? = Some((id, tx));
    // SAFETY: Swift copies the JSON synchronously before returning.
    unsafe { translate(payload.as_ptr(), mode, id, reply) };
    let result = tokio::time::timeout(Duration::from_secs(185), rx).await;
    let _ = take(id);
    match result {
        Ok(Ok(value)) => value,
        _ => Err("unavailable"),
    }
}
