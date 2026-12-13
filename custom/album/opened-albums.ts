import z from "zod";
import { registerAccountCache } from "#lib/api/account-caches.ts";
import { signedInProfileIdSnapshot } from "#lib/api/current-session.ts";

const entrySchema = z.object({
	cacheOwner: z.int().positive().optional(),
	albumId: z.number().int().nonnegative(),
	conversationId: z.string().min(1).max(200),
	messageId: z.string().min(1).max(200),
	sender: z.string().max(200),
	timestamp: z.number().finite().nonnegative(),
});
export type OpenedAlbum = z.infer<typeof entrySchema> & {
	status: "available" | "unavailable" | "unknown";
};
const prefix = "open-grind:album-history:v1:";
const limit = 1000;
function key() {
	const id = signedInProfileIdSnapshot();
	return id === null ? null : prefix + id;
}
function read(): z.infer<typeof entrySchema>[] {
	try {
		const k = key();
		if (k === null) return [];
		const raw: unknown = JSON.parse(localStorage.getItem(k) ?? "[]");
		if (!Array.isArray(raw)) return [];
		return raw.slice(-limit).flatMap((item) => {
			const parsed = entrySchema.safeParse(item);
			return parsed.success ? [parsed.data] : [];
		});
	} catch {
		return [];
	}
}
function write(entries: z.infer<typeof entrySchema>[]): boolean {
	try {
		const k = key();
		if (k === null) return false;
		localStorage.setItem(k, JSON.stringify(entries.slice(-limit)));
		return true;
	} catch {
		return false;
	}
}
export function rememberOpenedAlbum(entry: OpenedAlbum): boolean {
	const parsed = entrySchema.safeParse(entry);
	if (!parsed.success) return false;
	const entries = read().filter(
		(e) =>
			e.albumId !== entry.albumId || e.conversationId !== entry.conversationId,
	);
	return write([...entries, parsed.data]);
}
export function openedAlbums(): OpenedAlbum[] {
	return read().map((entry) => ({ ...entry, status: "unknown" }));
}
export function clearOpenedAlbums(): boolean {
	try {
		const k = key();
		if (k !== null) localStorage.removeItem(k);
		return true;
	} catch {
		return false;
	}
}
registerAccountCache({
	reset: () => {
		try {
			for (const k of Object.keys(localStorage))
				if (k.startsWith(prefix)) localStorage.removeItem(k);
		} catch {
			/* Storage unavailable. */
		}
	},
});
