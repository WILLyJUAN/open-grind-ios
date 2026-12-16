import { invoke } from "@tauri-apps/api/core";
import { getContext, setContext } from "svelte";
import { toast } from "svelte-sonner";
import { currentPlatform } from "#lib/platform/os.ts";
import { getLocale } from "#lib/i18n/index.ts";
import { argentine, plan } from "./rioplatense.ts";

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
		toggle: "Автоперевод", on: "Включён перевод с испанского на русский",
		off: "Автоперевод выключен", translate: "Перевести на 🇦🇷", undo: "Вернуть оригинал",
		error: "Apple Перевод недоступен. Проверьте загрузку испанского и русского языков и повторите попытку.",
		unsupported: "Для перевода Apple нужна iOS 18 или новее.",
	};
	if (locale.startsWith("es")) return {
		toggle: "Traducción automática", on: "Traducción de español a ruso activada",
		off: "Traducción desactivada", translate: "Traducir al español 🇦🇷", undo: "Restaurar original",
		error: "Traducción de Apple no disponible. Verificá las descargas de español y ruso e intentá de nuevo.",
		unsupported: "La traducción de Apple requiere iOS 18 o posterior.",
	};
	return {
		toggle: "Auto-translate", on: "Spanish to Russian translation on",
		off: "Auto-translation off", translate: "Translate to Spanish 🇦🇷", undo: "Restore original",
		error: "Apple Translation unavailable. Check your Spanish and Russian downloads and try again.",
		unsupported: "Apple Translation requires iOS 18 or later.",
	};
}

export function translatorFor(owner: number, conversation: string) {
	if (typeof window === "undefined" || currentPlatform() !== "ios") return null;
	return new ChatTranslation("open-grind:translate:v1:" + owner + ":" + conversation);
}

type Entry = { text: string; done: (text: string | null) => void };
export class ChatTranslation {
	enabled = $state(false);
	#key: string;
	#epoch = 0;
	#cache = new Map<string, Promise<string | null>>();
	#pending: Entry[] = [];
	#busy = false;
	#failed = false;

	constructor(key: string) {
		this.#key = key;
		try { this.enabled = localStorage.getItem(key) === "1"; } catch { /* session only */ }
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

	clear() {
		this.#epoch++;
		this.#failed = false;
		this.#cache.clear();
		for (const item of this.#pending.splice(0)) item.done(null);
	}

	async translate(text: string, reverse = false): Promise<string | null> {
		const epoch = this.#epoch;
		if (!this.enabled || !text.trim()) return null;
		if (!reverse && !/[a-záéíóúñü]/i.test(text.replace(/(?:https?:\/\/|www\.)\S+|[@#]\S+/gi, ""))) return null;
		const pieces = plan(text, reverse);
		const sources = pieces.flatMap(piece => "apple" in piece ? [piece.apple] : []);
		const translated: (string | null)[] = [];
		if (reverse) {
			for (let i = 0; i < sources.length; i += 12) {
				if (epoch !== this.#epoch) return null;
				const batch = await this.#send(sources.slice(i, i + 12), true, epoch);
				if (!batch.length) return null;
				translated.push(...batch);
			}
		} else {
			translated.push(...await Promise.all(sources.map(source => this.#enqueue(source))));
		}
		let index = 0;
		const results = pieces.map(piece => "literal" in piece ? piece.literal : translated[index++] ?? null);
		if (this.#epoch !== epoch || results.includes(null)) return null;
		const output = results.join("").trim();
		return output && output !== text.trim() ? output : null;
	}

	#enqueue(text: string) {
		const cached = this.#cache.get(text);
		if (cached) return cached;
		if (this.#failed) return null;
		const result = new Promise<string | null>(done => this.#pending.push({ text, done }));
		this.#cache.set(text, result);
		if (this.#cache.size > 120) this.#cache.delete(this.#cache.keys().next().value!);
		if (!this.#busy) {
			this.#busy = true;
			queueMicrotask(() => void this.#drain());
		}
		return result;
	}

	async #drain() {
		while (this.#pending.length) {
			const batch = this.#pending.splice(0, 12);
			const values = this.#failed ? [] : await this.#send(batch.map(item => item.text), false, this.#epoch);
			batch.forEach((entry, i) => entry.done(values[i] ?? null));
		}
		this.#busy = false;
	}

	async #send(texts: string[], reverse: boolean, epoch: number): Promise<string[]> {
		try {
			const result = await invoke<string[]>("translate_chat", { texts, reverse });
			if (result.length !== texts.length || result.some(s => !s.trim())) throw new Error();
			return reverse ? result.map(argentine) : result;
		} catch (reason) {
			if (epoch === this.#epoch && (reverse || !this.#failed)) {
				if (!reverse) this.#failed = true; // don't repeat a dismissed download prompt on every bubble
				const labels = translationLabels();
				toast.error(reason === "unsupported" ? labels.unsupported : labels.error);
			}
			return [];
		}
	}
}
