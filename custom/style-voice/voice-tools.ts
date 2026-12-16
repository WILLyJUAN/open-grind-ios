import { invoke } from "@tauri-apps/api/core";
import { getLocale } from "#lib/i18n/index.ts";
import { invokeRest } from "#lib/api/transport.ts";
import { mediaUrlSchema } from "#lib/model/media.ts";
import { fromBase64, toBase64 } from "#lib/util/base64.ts";
import z from "zod";

export const MAX_VOICE_BYTES = 4 * 1024 * 1024;
export const MAX_RECORD_SECONDS = 60;
export type SpeechLanguage = "es" | "en" | "ru";
export function formatVoiceTime(seconds: number) {
	const value = Math.max(0, Math.floor(Number.isFinite(seconds) ? seconds : 0));
	return Math.floor(value / 60) + ":" + String(value % 60).padStart(2, "0");
}
export function voiceContentType(value: string | null) {
	const type = value?.split(";")[0]?.trim().toLowerCase();
	return type?.startsWith("audio/") ? type : "audio/mp4";
}
export function voiceBlob(bytes: Uint8Array, type: string) {
	return new Blob([bytes.slice().buffer as ArrayBuffer], { type });
}
const nativeReply = z.object({
	error: z.string().optional(),
	data: z.string().optional(),
	durationMs: z.number().optional(),
	level: z.number().optional(),
	recording: z.boolean().optional(),
	text: z.string().optional(),
});
export async function voiceTool(action: string, payload: Record<string, unknown> = {}) {
	const result = nativeReply.parse(await invoke("voice_tool", { action, payload }));
	if (result.error) throw new Error(result.error);
	return result;
}
export async function uploadVoice(data: string, durationMs: number, profileId: number) {
	if (!data || data.length > Math.ceil(MAX_VOICE_BYTES / 3) * 4 || durationMs < 1 || durationMs > 60000)
		throw new Error("invalid");
	const path = "/v5/chat/media/upload?takenOnGrindr=false&length=" + Math.round(durationMs);
	const result = await invokeRest("upload_voice_message", {
		args: { data, durationMs: Math.round(durationMs), profileId: String(profileId) },
		requestInfo: { method: "POST", path },
	});
	return result.jsonParsed(z.object({ mediaId: z.int().nonnegative(), url: mediaUrlSchema }));
}
export async function recognizeVoice(bytes: Uint8Array, type: string, language: SpeechLanguage) {
	if (!bytes.length || bytes.length > MAX_VOICE_BYTES) throw new Error("invalid");
	const response = await voiceTool("transcribe", { data: toBase64(bytes), mime: type, language });
	if (!response.text?.trim()) throw new Error("unavailable");
	return response.text;
}
export function recordedBytes(data: string) {
	const bytes = fromBase64(data);
	if (!bytes.length || bytes.length > MAX_VOICE_BYTES) throw new Error("invalid");
	return bytes;
}
export function voiceLabels() {
	const locale = getLocale().toLowerCase();
	if (locale.startsWith("ru")) return {
		record: "Записать голосовое", stop: "Остановить", cancel: "Отмена", send: "Отправить",
		swipe: "← Свайп для отмены", loading: "Подождите…", voice: "Голосовое сообщение",
		play: "Загрузить и прослушать", transcribe: "Расшифровать", translated: "Перевод на русский",
		original: "Показать оригинал", showTranslation: "Показать перевод", language: "Язык записи",
		mic: "Разрешите микрофон в настройках iOS.", speech: "Разрешите распознавание речи в настройках iOS.",
		unavailable: "Не удалось обработать голосовое. Проверьте доступность языка и повторите попытку.",
		upload: "Не удалось отправить голосовое. Запись сохранена для повторной попытки.",
		unsupported: "Голосовые доступны на iOS.", expired: "Голосовое недоступно или истёк срок доступа.",
		translationFailed: "Перевод недоступен. Показан оригинальный текст.",
	};
	if (locale.startsWith("es")) return {
		record: "Grabar audio", stop: "Detener", cancel: "Cancelar", send: "Enviar",
		swipe: "← Deslizá para cancelar", loading: "Un momento…", voice: "Mensaje de voz",
		play: "Cargar y escuchar", transcribe: "Transcribir", translated: "Traducción al ruso",
		original: "Ver original", showTranslation: "Ver traducción", language: "Idioma del audio",
		mic: "Permití el micrófono en los ajustes de iOS.", speech: "Permití el reconocimiento de voz en los ajustes de iOS.",
		unavailable: "No se pudo procesar el audio. Verificá el idioma e intentá de nuevo.",
		upload: "No se pudo enviar el audio. Podés reintentar con la grabación.",
		unsupported: "Los audios están disponibles en iOS.", expired: "Audio no disponible o vencido.",
		translationFailed: "Traducción no disponible. Se muestra el original.",
	};
	return {
		record: "Record voice message", stop: "Stop", cancel: "Cancel", send: "Send",
		swipe: "← Swipe to cancel", loading: "Please wait…", voice: "Voice message",
		play: "Load and listen", transcribe: "Transcribe", translated: "Russian translation",
		original: "Show original", showTranslation: "Show translation", language: "Audio language",
		mic: "Allow microphone access in iOS Settings.", speech: "Allow speech recognition in iOS Settings.",
		unavailable: "Could not process audio. Check language availability and try again.",
		upload: "Could not send audio. Your recording is available to retry.",
		unsupported: "Voice recording is available on iOS.", expired: "Voice message unavailable or expired.",
		translationFailed: "Translation unavailable. Original transcript shown.",
	};
}
export function voiceError(error: unknown) {
	const labels = voiceLabels();
	const reason = error instanceof Error ? error.message : String(error);
	if (reason === "microphone") return labels.mic;
	if (reason === "speech-permission") return labels.speech;
	return labels.unavailable;
}
