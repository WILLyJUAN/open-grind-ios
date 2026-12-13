import { signedInProfileIdSnapshot } from "#lib/api/current-session.ts";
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
		!/^(image|video)\//.test(item.contentType)
	)
		return src;
	// This is a local ogmedia parameter. Never append it to the CDN URL.
	return src + "?album=" + [me, owner, album.albumId, item.contentId].join(".");
}
