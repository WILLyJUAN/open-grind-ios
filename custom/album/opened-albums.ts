import z from "zod";
import type { ApiResponseMessage } from "#lib/model/messaging/messages.ts";
import { beginAlbumOpen, persistentOwner } from "./album-cache.ts";
import { registerAccountCache } from "#lib/api/account-caches.ts";
import { signedInProfileIdSnapshot } from "#lib/api/current-session.ts";

const entrySchema = z.object({
	cacheOwner: z.int().positive().optional(),
	owner: z.int().positive().optional(),
	kind: z.enum(["once", "timed", "normal"]).optional(),
	albumId: z.number().int().nonnegative(),
	conversationId: z.string().min(1).max(200),
	messageId: z.string().min(1).max(200),
	sender: z.string().max(200),
	timestamp: z.number().finite().nonnegative(),
	openedAt: z.number().finite().nonnegative().optional(),
});
export type OpenedAlbum = z.infer<typeof entrySchema>;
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
export function rememberShares(
	messages: ApiResponseMessage[],
	sender: string,
	openedAt?: number,
): void {
	const me = signedInProfileIdSnapshot();
	if (me === null) return;
	const rows = new Map(
		read().map((row) => [row.conversationId + "/" + row.messageId, row]),
	);
	let changed = false;
	for (const message of messages) {
		const key = message.conversationId + "/" + message.messageId;
		if (message.unsent) {
			if (rows.delete(key)) changed = true;
			continue;
		}
		if (
			message.type !== "Album" &&
			message.type !== "ExpiringAlbum" &&
			message.type !== "ExpiringAlbumV2"
		)
			continue;
		const body = message.body;
		const owner = body.ownerProfileId ?? message.senderId;
		if (owner === me || message.senderId === me) continue;
		if (openedAt !== undefined) beginAlbumOpen(message);
		const previous = rows.get(key);
		const kind =
			body.expirationType === "ONCE"
				? "once"
				: message.type !== "Album" ||
					  body.expiresAt !== null ||
					  body.viewableUntil != null ||
					  (body.expirationType && body.expirationType !== "INDEFINITE")
					? "timed"
					: "normal";
		const parsed = entrySchema.safeParse({
			kind,
			owner,
			cacheOwner: persistentOwner(message),
			albumId: body.albumId,
			conversationId: message.conversationId,
			messageId: message.messageId,
			timestamp: message.timestamp,
			openedAt: openedAt ?? previous?.openedAt,
			sender: (sender && sender !== "Profile"
				? sender
				: previous?.sender || "Profile"
			).slice(0, 200),
		});
		if (!parsed.success) continue;
		rows.set(key, parsed.data);
		changed = true;
	}
	if (changed) write([...rows.values()].sort(byOpened));
}
function byOpened(a: OpenedAlbum, b: OpenedAlbum) {
	return (a.openedAt ?? 0) - (b.openedAt ?? 0) || a.timestamp - b.timestamp;
}
export function openedAlbums(): OpenedAlbum[] {
	return read().sort(byOpened).reverse();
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
