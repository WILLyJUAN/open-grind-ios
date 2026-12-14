import { signedInProfileIdSnapshot } from "#lib/api/current-session.ts";
import { invoke } from "@tauri-apps/api/core";
import { registerAccountCache } from "#lib/api/account-caches.ts";
import type { AlbumContentResponse } from "#lib/api/messaging/albums.ts";
import type { ApiResponseMessage } from "#lib/model/messaging/messages.ts";
import { currentPlatform } from "#lib/platform/os.ts";

export type AlbumShare = Extract<ApiResponseMessage, { type: "Album" | "ExpiringAlbum" | "ExpiringAlbumV2" }>;
export function isAlbumShare(message?: ApiResponseMessage): message is AlbumShare {
	return message?.type === "Album" || message?.type === "ExpiringAlbum" || message?.type === "ExpiringAlbumV2";
}

// A zero date alone cannot establish either unlimited or time-limited access.
export function ambiguousZeroDate({ body: b }: AlbumShare): boolean {
	return (b.expirationType == null || b.expirationType === "INDEFINITE")
		&& (b.expiresAt === 0 || b.viewableUntil === 0)
		&& (b.expiresAt == null || b.expiresAt === 0)
		&& (b.viewableUntil == null || b.viewableUntil === 0);
}

// A timestamp without a sharing type isn't enough to identify the sender's choice.
export function needsDurationRefresh(message: AlbumShare): boolean {
	const b = message.body;
	return ambiguousZeroDate(message) ||
		(b.expirationType == null && (b.expiresAt != null || b.viewableUntil != null));
}

export function albumDuration(message: AlbumShare): "normal" | "once" | "timed" | "unknown" {
	const b = message.body;
	if (b.expirationType === "ONCE") return "once";
	if (b.expirationType === "UNKNOWN" || needsDurationRefresh(message)) return "unknown";
	// Chat messages can retain the legacy variant name after a sender updates
	// the grant. Only accept an explicit indefinite grant for such variants.
	if (b.expirationType === "INDEFINITE")
		return b.expiresAt === null && b.viewableUntil == null ? "normal" : "unknown";
	if (b.expirationType != null || b.expiresAt !== null || b.viewableUntil != null) return "timed";
	return message.type === "Album" ? "normal" : "unknown";
}

export function durationNotice(message: AlbumShare): string {
	if (ambiguousZeroDate(message))
		return "The album returned a zero expiry date. Unlimited access could not be confirmed.";
	const b = message.body;
	switch (b.expirationType) {
		case "TEN_MINUTES": return "This album has a 10-minute sharing limit.";
		case "ONE_HOUR": return "This album has a 1-hour sharing limit.";
		case "ONE_DAY": return "This album has a 24-hour sharing limit.";
		case "ONCE": return "View-once albums cannot be saved.";
		case "INDEFINITE": return "The sharing period and expiry date disagree. Reopen the chat to refresh.";
		case "UNKNOWN": return "The server did not confirm whether this share has a time limit.";
	}
	if (needsDurationRefresh(message))
		return "The message includes a date but no sharing period. Unlimited access could not be confirmed.";
	return "The server did not confirm whether this share has a time limit.";
}

export function albumCandidateOwner(message?: ApiResponseMessage): number | undefined {
	if (!isAlbumShare(message) || message.unsent || albumDuration(message) !== "normal") return;
	const me = signedInProfileIdSnapshot();
	const owner = message.body.ownerProfileId;
	// Null can mean locked or expired. Never infer a save grant from senderId.
	if (me === null || typeof owner !== "number" || owner <= 0 || owner === me || owner !== message.senderId) return;
	return owner;
}

export function persistentOwner(message?: ApiResponseMessage): number | undefined {
	if (!isAlbumShare(message) || !message.body.isViewable) return;
	return albumCandidateOwner(message);
}

export function albumMediaUrl(
	src: string,
	album: AlbumContentResponse,
	item: AlbumContentResponse["content"][number],
	owner?: number,
): string {
	if (
		owner === undefined ||
		__DEMO__ ||
		!src.startsWith("ogmedia://") ||
		currentPlatform() !== "ios"
	)
		return src;
	const me = signedInProfileIdSnapshot();
	if (
		me === null ||
		owner === me ||
		album.profileId !== owner ||
		!album.albumViewable ||
		item.processing ||
		// Received content can use -1 where our own content omits the counter.
		(item.remainingViews !== undefined && item.remainingViews !== -1) ||
		// The API label can be a bare file extension or a generic MIME type.
		// The native reader validates the delivered photo/video response.
		!item.url.startsWith("https://")
	)
		return src;
	// This is a local ogmedia parameter. Never append it to the CDN URL.
	return src + "?album=" + [me, owner, album.albumId, item.contentId].join(".");
}

// Last attempt only, kept in memory. Never store media URLs or raw IPC errors.
type Attempt = { album: number; status: string; saved: boolean };
let last: Attempt | undefined;
const pending = new Set<Promise<void>>();
registerAccountCache({
	reset: () => {
		last = undefined;
		pending.clear();
	},
});

export function beginAlbumOpen(message: ApiResponseMessage) {
	if (!isAlbumShare(message)) return;
	const duration = albumDuration(message);
	const status = duration !== "normal" ? durationNotice(message)
		: persistentOwner(message) !== undefined ? "Tap Save in the album viewer to download photos and videos."
		: !message.body.isViewable ? "This album is locked."
		: "Could not verify this album’s sender or account.";
	last = { album: message.body.albumId, status, saved: false };
}

export function reportAlbumItems(
	albumId: number,
	album: AlbumContentResponse,
	slides: { url: string }[],
	owner: number,
) {
	if (!last || last.album !== albumId || last.saved) return;
	if (album.albumId !== albumId || album.profileId !== owner)
		last.status = "Album or sender details did not match.";
	else if (!album.albumViewable)
		last.status = "The album response marked it as locked.";
	else if (!slides.length) last.status = "No files are ready to view yet.";
	else if (!slides.some((s) => s.url.includes("?album="))) {
		const limited = album.content.some(
			(item) => item.remainingViews !== undefined && item.remainingViews !== -1,
		);
		last.status = limited
			? "These files have a view limit."
			: "No supported media link was available for offline saving.";
	} else if (
		!slides.some(
			(s) =>
				s.url.startsWith("ogmedia://localhost/i") && s.url.includes("?album="),
		)
	) {
		last.status =
			"Only fully loaded videos appear here. Photos may have a view limit.";
	}
}

export function confirmPhoto(albumId: number, src: string): Promise<void> {
	const attempt = last;
	if (
		!attempt ||
		attempt.album !== albumId ||
		!src.startsWith("ogmedia://localhost/i") ||
		!src.includes("?album=")
	)
		return Promise.resolve();
	const task = invoke<void>("confirm_album_photo", { src })
		.then(() => {
			attempt.status = "";
			attempt.saved = true;
		})
		.catch((reason: unknown) => {
			if (attempt.saved) return;
			switch (reason) {
				case "missing":
					attempt.status =
						"Photo loaded, but no local copy was found. Open it again.";
					break;
				case "format":
					attempt.status = "The downloaded photo format was not recognized.";
					break;
				case "account":
					attempt.status = "The active account changed during saving.";
					break;
				case "write":
				case "storage":
					attempt.status = "Could not write the photo. Check iPhone storage.";
					break;
				default:
					attempt.status =
						"The app could not confirm the local photo. Try reopening the chat.";
			}
		})
		.finally(() => pending.delete(task));
	pending.add(task);
	return task;
}

const saveChanges = new Set<() => void>();
export function watchAlbumSaves(listener: () => void) {
	saveChanges.add(listener);
	return () => { saveChanges.delete(listener); };
}

// A user-initiated transfer belongs to the account, not the mounted lightbox.
// Keep the status only in memory. A slow video must not hold up the gallery.
export function trackAlbumSave(album: number, task: Promise<string>): Promise<string> {
	const attempt = { album, status: "Saving album…", saved: false };
	last = attempt;
	return task.then((result) => {
		if (last === attempt) {
			attempt.saved = result.startsWith("Saved ");
			attempt.status = result || "Saving stopped. Open the album to retry.";
		}
		for (const changed of saveChanges) changed();
		return result;
	});
}

export async function lastAlbumAttempt() {
	await Promise.all([...pending]);
	return last;
}
