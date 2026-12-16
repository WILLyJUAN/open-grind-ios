// Per-account, per-conversation exact-match preferences. Nothing is saved
// until the user presses Save. No broad replacement rules are learned from
// their corrections; a changed name/date/etc. is a different source.
import { keepsSourceAnchors } from "./rioplatense-v2.ts";

type StorageLike = Pick<Storage, "getItem" | "setItem" | "removeItem">;
type Correction = { source: string; target: string; savedAt: number };
const MAX = 50;
const MAX_CHARS = 400;
const MAX_AGE = 90 * 86400000;
const MAX_JSON = 160000;

function valid(source: string, target: string): boolean {
	return source.length > 0 && source.length <= MAX_CHARS
		&& target.length > 0 && target.length <= MAX_CHARS
		&& /[а-яё]/iu.test(source)
		&& /[a-záéíóúñü]/iu.test(target)
		&& !/[а-яё]/iu.test(target.replace(/(?:https?:\/\/|www\.)\S+|[@#]\S+/giu, ""))
		&& keepsSourceAnchors(source, target);
}

export function correctionKey(chatKey: string) {
	return chatKey + ":corrections:v2";
}

export function readCorrections(storage: StorageLike, key: string, now = Date.now()): Correction[] {
	try {
		const raw = storage.getItem(key);
		if (!raw || raw.length > MAX_JSON) return [];
		const rows: unknown = JSON.parse(raw);
		if (!Array.isArray(rows)) return [];
		const unique = new Map<string, Correction>();
		for (const row of rows) {
			if (!row || typeof row !== "object" || !("source" in row)
				|| !("target" in row) || !("savedAt" in row)) continue;
			if (typeof row.source !== "string" || typeof row.target !== "string"
				|| typeof row.savedAt !== "number" || !Number.isFinite(row.savedAt)
				|| row.savedAt > now || row.savedAt < now - MAX_AGE
				|| !valid(row.source, row.target)) continue;
			const old = unique.get(row.source);
			if (!old || old.savedAt < row.savedAt) unique.set(row.source, { source: row.source, target: row.target, savedAt: row.savedAt });
		}
		const result = [...unique.values()].sort((a, b) => b.savedAt - a.savedAt).slice(0, MAX);
		// Physically prune expired/invalid/overflow entries on access.
		// Never create a new correction during a read.
		if (rows.length !== result.length) {
			try {
				if (result.length) storage.setItem(key, JSON.stringify(result));
				else storage.removeItem(key);
			} catch { /* Return the filtered in-memory list anyway. */ }
		}
		return result;
	} catch { return []; }
}

export function findCorrection(storage: StorageLike, key: string, source: string, now = Date.now()) {
	return readCorrections(storage, key, now).find(row => row.source === source.trim())?.target;
}

export function saveCorrection(storage: StorageLike, key: string, source: string, target: string, now = Date.now()): boolean {
	source = source.trim();
	target = target.trim();
	if (!valid(source, target)) return false;
	try {
		const next = [{ source, target, savedAt: now },
			...readCorrections(storage, key, now).filter(row => row.source !== source)].slice(0, MAX);
		storage.setItem(key, JSON.stringify(next));
		return true;
	} catch { return false; }
}

export function clearCorrections(storage: StorageLike, key: string): boolean {
	try { storage.removeItem(key); return true; } catch { return false; }
}
