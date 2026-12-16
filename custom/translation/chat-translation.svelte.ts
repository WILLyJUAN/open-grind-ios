import { invoke } from "@tauri-apps/api/core";
import { getContext, setContext } from "svelte";
import { toast } from "svelte-sonner";
import { currentPlatform } from "#lib/platform/os.ts";
import { getLocale } from "#lib/i18n/index.ts";
import { language, preceding, type Source } from "./chat-language.ts";
import { argentine, plan } from "./rioplatense.ts";
import { keepsSourceAnchors, naturalizeSpanish } from "./rioplatense-v2.ts";
import { correctionKey, findCorrection, saveCorrection, clearCorrections, readCorrections } from "./correction-memory.ts";

const context = Symbol("chat translation");
type Reader = () => ChatTranslation | null;

export function useTranslation(): Reader {
	return getContext<Reader | undefined>(context) ?? (() => null);
}

export function provideTranslation(read: Reader) {
	setContext(context, read);
}

export function translationLabels() {
	const locale = getLocale().toLowerCase();
	if (locale.startsWith("ru")) return {
		toggle: "Автоперевод", on: "Перевод с испанского и английского на русский включён",
		off: "Автоперевод выключен", autoSend: "Автоотправка на испанском", showOriginal: "Показать оригинал", showTranslation: "Показать перевод", translate: "Перевести на 🇦🇷", undo: "Вернуть оригинал",
		error: "Apple Перевод недоступен. Проверьте загрузку нужных языков и повторите попытку.",
		unsupported: "Для перевода Apple нужна iOS 18 или новее.",
		saveCorrection: "Запомнить исправленный перевод", correctionSaved: "Вариант сохранён", correctionFailed: "Сохранить не удалось. Проверьте язык, ссылки и числа.",
		clearCorrections: "Удалить мои варианты", clearConfirm: "Удалить все сохранённые варианты в этом чате?", correctionsCleared: "Варианты удалены",
		anchorMismatch: "Перевод изменил числа, ссылки или эмодзи. Проверьте текст перед отправкой.",
	};
	if (locale.startsWith("es")) return {
		toggle: "Traducción automática", on: "Traducción de español e inglés a ruso activada",
		off: "Traducción desactivada", autoSend: "Envío automático en español", showOriginal: "Ver original", showTranslation: "Ver traducción", translate: "Traducir al español 🇦🇷", undo: "Restaurar original",
		error: "Traducción de Apple no disponible. Verificá los idiomas descargados e intentá de nuevo.",
		unsupported: "La traducción de Apple requiere iOS 18 o posterior.",
		saveCorrection: "Guardar traducción corregida", correctionSaved: "Versión guardada", correctionFailed: "No se pudo guardar. Revisá el idioma, los enlaces y los números.",
		clearCorrections: "Borrar mis versiones", clearConfirm: "¿Borrar todas las versiones guardadas de este chat?", correctionsCleared: "Versiones borradas",
		anchorMismatch: "La traducción cambió números, enlaces o emojis. Revisá el texto antes de enviarlo.",
	};
	return {
		toggle: "Auto-translate", on: "Spanish and English to Russian translation on",
		off: "Auto-translation off", autoSend: "Auto-send in Spanish", showOriginal: "Show original", showTranslation: "Show translation", translate: "Translate to Spanish 🇦🇷", undo: "Restore original",
		error: "Apple Translation unavailable. Check your downloaded languages and try again.",
		unsupported: "Apple Translation requires iOS 18 or later.",
		saveCorrection: "Remember corrected translation", correctionSaved: "Version saved", correctionFailed: "Could not save. Check language, links and numbers.",
		clearCorrections: "Clear my versions", clearConfirm: "Clear all saved versions in this chat?", correctionsCleared: "Versions cleared",
		anchorMismatch: "Translation changed numbers, links or emoji. Review the text before sending.",
	};
}

type Messages = () => Parameters<typeof preceding>[0];
export function translatorFor(owner: number, conversation: string, messages?: Messages) {
	if (typeof window === "undefined" || currentPlatform() !== "ios") return null;
	return new ChatTranslation("open-grind:translate:v1:" + owner + ":" + conversation, messages);
}

const inForeground = () => typeof document === "undefined" || !document.hidden;

type Entry = { source: Source; text: string; done: (text: string | null) => void };
export class ChatTranslation {
	foreground = $state(inForeground());
	enabled = $state(false);
	autoSend = $state(false);
	correctionCount = $state(0);
	#autoSendEpoch = 0;
	#key: string;
	#epoch = 0;
	#cache = new Map<string, Promise<string | null>>();
	#pending: Entry[] = [];
	#busy = false;
	#failed = new Set<Source>();
	#messages: Messages;

	constructor(key: string, messages: Messages = () => []) {
		this.#messages = messages;
		this.#key = key;
		try {
			this.enabled = localStorage.getItem(key) === "1";
			this.autoSend = localStorage.getItem(key + ":auto-send") === "1";
			this.correctionCount = readCorrections(localStorage, correctionKey(key)).length;
		} catch { /* session only */ }
	}

	toggle() {
		this.enabled = !this.enabled;
		this.clear();
		try {
			if (this.enabled) localStorage.setItem(this.#key, "1");
			else localStorage.removeItem(this.#key);
		} catch { /* Private storage may be unavailable. */ }
		const labels = translationLabels();
		toast.info(this.enabled ? labels.on : labels.off);
	}

	toggleAutoSend() {
		this.autoSend = !this.autoSend;
		this.#autoSendEpoch++;
		try {
			if (this.autoSend) localStorage.setItem(this.#key + ":auto-send", "1");
			else localStorage.removeItem(this.#key + ":auto-send");
		} catch { /* session only */ }
	}

	rememberCorrection(source: string, target: string): boolean {
		try {
			const key = correctionKey(this.#key);
			if (!saveCorrection(localStorage, key, source, target)) return false;
			this.correctionCount = readCorrections(localStorage, key).length;
			// Do not send a result already awaiting a now-obsolete preference.
			this.#autoSendEpoch++;
			return true;
		} catch { return false; }
	}

	forgetCorrections(): boolean {
		try {
			if (!clearCorrections(localStorage, correctionKey(this.#key))) return false;
			this.correctionCount = 0;
			this.#autoSendEpoch++;
			return true;
		} catch { return false; }
	}

	async prepareOutgoing(text: string): Promise<string | null> {
		if (!this.autoSend || !/[а-яё]/i.test(text.replace(/(?:https?:\/\/|www\.)\S+|[@#]\S+/gi, ""))) return text;
		const epoch = this.#epoch;
		const mode = this.#autoSendEpoch;
		const result = await this.translate(text, true);
		if (!this.autoSend || epoch !== this.#epoch || mode !== this.#autoSendEpoch) return null;
		if (result && !keepsSourceAnchors(text, result)) {
			toast.error(translationLabels().anchorMismatch);
			return null;
		}
		return result;
	}

	setForeground(visible: boolean) {
		this.foreground = visible;
		if (!visible) this.clear();
	}

	clear() {
		this.#epoch++;
		this.#failed.clear();
		this.#cache.clear();
		for (const item of this.#pending.splice(0)) item.done(null);
	}

	async translate(text: string, reverse = false, messageId?: string): Promise<string | null> {
		const epoch = this.#epoch;
		if (!inForeground() || (!this.enabled && !(reverse && this.autoSend)) || !text.trim()) return null;
		if (!reverse && !/[a-záéíóúñü]/i.test(text.replace(/(?:https?:\/\/|www\.)\S+|[@#]\S+/gi, ""))) return null;
		if (reverse) {
			try {
				const saved = findCorrection(localStorage, correctionKey(this.#key), text);
				if (saved) return saved;
			} catch { /* Corrections unavailable; use the existing translator. */ }
		}
		const history = reverse || messageId !== undefined ? preceding(this.#messages(), messageId) : [];
		const pieces = plan(text, reverse, history);
		const sources = pieces.flatMap(piece => "apple" in piece ? [piece.apple] : []);
		const translated: (string | null)[] = [];
		if (reverse) {
			for (let i = 0; i < sources.length; i += 12) {
				if (epoch !== this.#epoch) return null;
				const batch = await this.#send(sources.slice(i, i + 12), "ru", epoch);
				if (!batch.length) return null;
				translated.push(...batch.map(value => argentine(value, text)));
			}
		} else {
			translated.push(...await Promise.all(sources.map(phrase => this.#enqueue(phrase, language(phrase, history)))));
		}
		let index = 0;
		const results = pieces.map(piece => "literal" in piece ? piece.literal : translated[index++] ?? null);
		if (this.#epoch !== epoch || results.includes(null)) return null;
		const joined = results.join("").trim();
		const output = reverse ? naturalizeSpanish(joined, text) : joined;
		return output && output !== text.trim() ? output : null;
	}

	#enqueue(text: string, source: Source) {
		const key = source + ":" + text;
		const cached = this.#cache.get(key);
		if (cached) return cached;
		if (!inForeground() || this.#pending.length >= 48 || this.#failed.has(source)) return null;
		const result = new Promise<string | null>(done => this.#pending.push({ text, source, done }));
		this.#cache.set(key, result);
		if (this.#cache.size > 120) this.#cache.delete(this.#cache.keys().next().value!);
		if (!this.#busy) {
			this.#busy = true;
			queueMicrotask(() => void this.#drain());
		}
		return result;
	}

	async #drain() {
		while (this.#pending.length && inForeground()) {
			const source = this.#pending[0]!.source;
			// Apple sessions require a single language. When a line has no
			// reliable hint, ask NaturalLanguage about just that line on iOS.
			const batch: Entry[] = [];
			const limit = source === "auto" ? 1 : 12;
			while (batch.length < limit && this.#pending[0]?.source === source)
				batch.push(this.#pending.shift()!);
			const epoch = this.#epoch;
			const values = this.#failed.has(source) ? [] : await this.#send(batch.map(item => item.text), source, epoch);
			batch.forEach((entry, i) => entry.done(epoch === this.#epoch ? values[i] ?? null : null));
		}
		if (!inForeground()) this.clear();
		this.#busy = false;
	}

	async #send(texts: string[], source: Source, epoch: number): Promise<string[]> {
		if (!inForeground() || epoch !== this.#epoch) return [];
		try {
			const result = await invoke<string[]>("translate_chat", { texts, source });
			if (!inForeground() || epoch !== this.#epoch) return [];
			if (result.length !== texts.length || result.some(s => !s.trim())) throw new Error();
			return result;
		} catch (reason) {
			if (inForeground() && epoch === this.#epoch && !this.#failed.has(source)) {
				if (source !== "ru") this.#failed.add(source); // don't repeat a dismissed download prompt on every bubble
				const labels = translationLabels();
				toast.error(reason === "unsupported" ? labels.unsupported : labels.error);
			}
			return [];
		}
	}
}
