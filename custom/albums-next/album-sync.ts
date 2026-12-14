import { invoke } from "@tauri-apps/api/core";
import { accountEpoch, isAccountEpochCurrent, registerAccountCache } from "#lib/api/account-caches.ts";
import { signedInProfileIdSnapshot } from "#lib/api/current-session.ts";
import { getSingleMessage, refreshMessagesById } from "#lib/api/messaging/messages.ts";
import type { ApiResponseMessage } from "#lib/model/messaging/messages.ts";
import { currentPlatform } from "#lib/platform/os.ts";
import type { AlbumSaveDebug } from "./album-save-debug.ts";
import { albumCandidateOwner, isAlbumShare, persistentOwner } from "./album-cache.ts";
import { rememberShares, type OpenedAlbum } from "./opened-albums.ts";

export type ShareRef = Pick<OpenedAlbum, "conversationId" | "messageId" | "albumId"> & { owner: number };
type MediaRef = { url: string; contentId: number };
type Status = { eligible: number; saved: number; failed: number };
export const hasAlbumDisk = () => !__DEMO__ && currentPlatform() === "ios";
export const albumKey = (ref: ShareRef) => ref.owner + "/" + ref.albumId;
export function reference(message: ApiResponseMessage | undefined, fromHistory = false): ShareRef | undefined {
	const owner = fromHistory ? albumCandidateOwner(message) : persistentOwner(message);
	if (owner === undefined || !isAlbumShare(message)) return;
	const { conversationId, messageId } = message;
	return { owner, conversationId, messageId, albumId: message.body.albumId };
}

// Never use history as proof of entitlement. Do not accept a different sender,
// conversation, album, expired message or an unavailable account after an await.
export async function verifyShare(ref: ShareRef, current: () => boolean, _debug?: AlbumSaveDebug) {
	const epoch = accountEpoch();
	const me = signedInProfileIdSnapshot();
	const valid = () => current() && isAccountEpochCurrent(epoch) && me !== null && me === signedInProfileIdSnapshot();
	const pathPart = (s: string) => s.length > 0 && s.length <= 200 && !/[\\/?#%\s]/.test(s) && s !== "." && s !== "..";
	if (!valid() || !pathPart(ref.conversationId) || !pathPart(ref.messageId)) return;
	const { conversationId, messageId } = ref;
	let { message } = await getSingleMessage({ conversationId, messageId });
	const matches = (candidate: ApiResponseMessage) =>
		candidate.conversationId === conversationId && candidate.messageId === messageId && candidate.senderId === ref.owner;
	if (!valid() || !matches(message)) return;
	// If the legacy endpoint's decoder has no usable album payload, try the
	// standard chat refresh. Never retry a clear denial, mismatched ID or a
	// message withdrawn by its sender.
	if (message.type === "Unknown" && !message.unsent) {
		const { messages } = await refreshMessagesById({ conversationId, messageIds: [messageId] });
		if (!valid() || messages.length !== 1 || !messages[0] || !matches(messages[0])) return;
		message = messages[0];
	}
	if (message.unsent || (isAlbumShare(message) && message.body.albumId === ref.albumId && message.senderId === ref.owner))
		rememberShares([message], "Profile");
	if (!isAlbumShare(message) || message.body.albumId !== ref.albumId || persistentOwner(message) !== ref.owner) return;
	return message;
}

export function allowedMedia<T extends MediaRef>(slides: T[], ref: ShareRef): T[] {
	const me = signedInProfileIdSnapshot();
	if (me === null || !hasAlbumDisk()) return [];
	return slides.filter(({ url, contentId }) => {
		if (![me, ref.owner, ref.albumId, contentId].every((n) => Number.isSafeInteger(n) && n > 0) || me === ref.owner) return false;
		// WebKit retries carry a local counter. Never forward it to the CDN.
		const [path, tag, rest] = url.replace(/&retry=[0-9]+$/, "").split("?");
		return !!path && /^ogmedia:\/\/localhost\/[iv][a-zA-Z0-9_-]+$/.test(path)
			&& rest === undefined && tag === "album=" + [me, ref.owner, ref.albumId, contentId].join(".");
	});
}

let queue: Promise<void> = Promise.resolve();
const pending = new Map<string, Promise<Status>>();
registerAccountCache({ reset: () => { pending.clear(); queue = Promise.resolve(); } });

// Work on one file / native block at a time. No signed links enter storage,
// errors, progress messages or logs. The native command confirms all blocks.
export function saveAlbum(
	ref: ShareRef,
	slides: MediaRef[],
	current: () => boolean,
	debug?: AlbumSaveDebug,
): Promise<Status> {
	const epoch = accountEpoch();
	const me = signedInProfileIdSnapshot();
	const valid = () => current() && isAccountEpochCurrent(epoch) && me !== null && me === signedInProfileIdSnapshot();
	const files = allowedMedia(slides, ref);
	const count = { eligible: files.length, saved: 0, failed: 0 };
	if (!valid() || !files.length) {
		debug?.step("Stopped");
		return Promise.resolve(count);
	}
	const id = [epoch, me, ref.owner, ref.albumId, ref.messageId, ...files.map((file) => file.contentId)].join(":");
	const inFlight = pending.get(id);
	if (inFlight) {
		debug?.step("Already queued");
		return inFlight;
	}
	const task = queue.then(async () => {
		if (!valid()) {
			debug?.step("Stopped");
			return count;
		}
		debug?.step("Recheck");
		try {
			if (!(await verifyShare(ref, valid, debug))) return { ...count, failed: count.eligible };
		} catch {
			debug?.step("Recheck failed");
			return { ...count, failed: count.eligible };
		}
		debug?.step("Write");
		for (const file of files) {
			const url = file.url.replace(/&retry=[0-9]+$/, "");
			if (!valid()) break;
			try {
				let offset = 0;
				for (;;) {
					if (!valid()) return count;
					const next = await invoke<number>("cache_album_block", { src: url, offset });
					if (!valid()) return count;
					if (next === 0) { count.saved++; break; }
					if (!Number.isSafeInteger(next) || next !== offset + 2 * 1024 * 1024 || next >= 500_000_000)
						throw new Error("Invalid album range");
					offset = next;
				}
			} catch (error) {
				if (count.failed === 0) debug?.writeFailure(error);
				count.failed++;
			}
		}
		return count;
	});
	pending.set(id, task);
	const release = () => { if (pending.get(id) === task) pending.delete(id); };
	queue = task.then(release, release);
	return task;
}
