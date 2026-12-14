import { signedInProfileIdSnapshot } from "#lib/api/current-session.ts";
import { invoke } from "@tauri-apps/api/core";
import { registerAccountCache } from "#lib/api/account-caches.ts";
import type { AlbumContentResponse } from "#lib/api/messaging/albums.ts";
import type { ApiResponseMessage } from "#lib/model/messaging/messages.ts";
import { currentPlatform } from "#lib/platform/os.ts";

// Only an ordinary, indefinite incoming share can opt into persistence.
// Ordinary shares may omit expirationType or send null. Unrecognized
// restrictions are kept distinct by the message decoder.
export function persistentOwner(
	message?: ApiResponseMessage,
): number | undefined {
	if (!message || message.type !== "Album" || message.unsent) return;
	const me = signedInProfileIdSnapshot();
	const body = message.body;
	const owner = body.ownerProfileId ?? message.senderId;
	if (
		me === null ||
		message.senderId === me ||
		owner === me ||
		owner !== message.senderId ||
		owner <= 0 ||
		!body.isViewable ||
		body.expiresAt !== null ||
		body.viewableUntil != null ||
		(body.expirationType != null && body.expirationType !== "INDEFINITE")
	)
		return;
	return owner;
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
		!item.url.startsWith("https://") ||
		!/^(image\/|video\/|(?:photo|image|jpe?g|png|webp)$)/i.test(
			item.contentType,
		)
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
	if (
		message.type !== "Album" &&
		message.type !== "ExpiringAlbum" &&
		message.type !== "ExpiringAlbumV2"
	)
		return;
	const body = message.body;
	const status =
		persistentOwner(message) !== undefined
			? "Waiting for a full photo or video. Reopen the album if loading stopped."
			: body.expirationType === "ONCE"
				? "View-once albums stay in the chat."
				: body.expirationType === "UNKNOWN"
					? "Unknown album duration. Offline saving skipped."
					: body.expiresAt != null || body.viewableUntil != null
						? "This share has a time limit."
						: message.type !== "Album" ||
							  (body.expirationType != null &&
									body.expirationType !== "INDEFINITE")
							? "This message is marked as expiring."
							: !body.isViewable
								? "This album is locked."
								: "Could not verify this album’s sender or account.";
	last = { album: body.albumId, status, saved: false };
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

export async function lastAlbumAttempt() {
	await Promise.all([...pending]);
	return last;
}
