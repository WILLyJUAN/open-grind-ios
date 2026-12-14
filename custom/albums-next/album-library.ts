import { accountEpoch, isAccountEpochCurrent } from "#lib/api/account-caches.ts";
import { ApiError } from "#lib/api/api-error.ts";
import { signedInProfileIdSnapshot } from "#lib/api/current-session.ts";
import { getConversations } from "#lib/api/messaging/conversations.ts";
import { getConversationMessages, sendMessage } from "#lib/api/messaging/messages.ts";
import { albumReplyTarget, loadAlbumSlides, type AlbumSlide } from "#lib/components/album/album-lightbox.ts";
import { matureContentCovered } from "#lib/components/mature-content/mature-content.ts";
import { draftFromAlbumContent, type ApiResponseMessage } from "#lib/model/messaging/messages.ts";
import { albumKey, allowedMedia, hasAlbumDisk, reference, saveAlbum, verifyShare, type ShareRef } from "./album-sync.ts";
import { rememberShares, type OpenedAlbum } from "./opened-albums.ts";

export type Card = ShareRef & { sender: string; at: number };

// The latest share, not the most recently tapped one, decides eligibility.
// Older or orphaned cache entries have no standing to reveal content.
export function albumCards(entries: OpenedAlbum[]): Card[] {
	const seen = new Set<string>();
	const rows: Card[] = [];
	for (const e of [...entries].sort((a, b) => b.timestamp - a.timestamp)) {
		if (!e.owner || !e.albumId) continue;
		const ref = { ...e, owner: e.owner };
		const key = albumKey(ref);
		if (seen.has(key)) continue;
		seen.add(key);
		if (e.kind !== "normal" || e.owner !== e.cacheOwner || e.owner === signedInProfileIdSnapshot()) continue;
		rows.push({ ...ref, at: e.openedAt ?? e.timestamp });
	}
	return rows.sort((a, b) => b.at - a.at);
}

// A chat link never grants access to a preview or to a stored file.
export function albumChatLinks(entries: OpenedAlbum[], cards: Card[]) {
	const represented = new Set(cards.map(albumKey));
	const byAlbum = new Map<string, OpenedAlbum>();
	for (const entry of [...entries].sort((a, b) => b.timestamp - a.timestamp)) {
		if (!entry.owner || !entry.albumId || entry.owner === signedInProfileIdSnapshot()) continue;
		const key = entry.owner + "/" + entry.albumId;
		if (!represented.has(key) && !byAlbum.has(key)) byAlbum.set(key, entry);
	}
	return Array.from(byAlbum, ([key, { sender, conversationId }]) => ({ key, sender, conversationId }));
}

export async function openVerified(ref: ShareRef, current: () => boolean) {
	const epoch = accountEpoch();
	const valid = () => current() && isAccountEpochCurrent(epoch) && !matureContentCovered();
	const message = await verifyShare(ref, valid);
	if (!message || !valid()) return;
	const slides = await loadAlbumSlides(ref.albumId, ref.owner);
	if (!valid()) return;
	const content = hasAlbumDisk() ? allowedMedia(slides, ref) : slides.filter((item) =>
		item.url && !item.processing && (item.remainingViews === undefined || item.remainingViews === -1));
	if (!content.length) return;
	return { message, slides: content };
}

// This is only called by the viewer's explicit Send action. Re-check the
// original conversation and slide, never use a display name as a recipient.
export async function replyToAlbum(ref: ShareRef, slide: AlbumSlide, text: string, current: () => boolean) {
	if (!text.trim()) return false;
	const checked = await openVerified(ref, current);
	const fresh = checked?.slides.find((s) => s.contentId === slide.contentId);
	if (!checked || !fresh || !current()) return false;
	const target = albumReplyTarget({
		album: { ...checked.message.body, ownerProfileId: ref.owner }, slide: fresh,
	});
	await sendMessage({
		toUserId: ref.owner,
		message: draftFromAlbumContent({ target, text }).outbound,
	});
	return true;
}

type Exclusion = "singleView" | "timed" | "unknownDuration" | "locked" | "owner";
type SyncIssue = "history" | "unrecognized" | Exclusion | "verify" | "media" | "write";

// Explain the original eligibility decision, without changing it or storing
// profile IDs, dates, album IDs, message content, or signed links.
function explainExclusion(msg: Extract<ApiResponseMessage, { type: "Album" | "ExpiringAlbum" | "ExpiringAlbumV2" }>): Exclusion {
	const b = msg.body;
	if (b.expirationType === "ONCE") return "singleView";
	if (b.expirationType === "UNKNOWN") return "unknownDuration";
	if (b.expiresAt !== null || b.viewableUntil != null || (b.expirationType != null && b.expirationType !== "INDEFINITE")) return "timed";
	if (msg.type !== "Album") return "unknownDuration";
	if (!b.isViewable || msg.unsent) return "locked";
	return "owner";
}
export type Progress = { issues?: Partial<Record<SyncIssue, number>>; chats: number; seenShares: number; unknownShares: number; albums: number; saved: number; failed: number; skipped: number };
const stopOn = (e: unknown) => e instanceof ApiError
	&& (e.retryable || e.response?.status === 401 || e.kind === "RateLimited" || e.kind === "Recaptcha" || e.kind === "Banned");

// Explicit foreground sync only. The chat read-marker API is never called.
// Pages, conversations, cursors and album identities are deduplicated.
export async function syncAll(current: () => boolean, report: (state: Progress) => void) {
	const epoch = accountEpoch();
	const me = signedInProfileIdSnapshot();
	const valid = () => current() && !matureContentCovered() && isAccountEpochCurrent(epoch)
		&& me !== null && signedInProfileIdSnapshot() === me;
	const progress: Progress = { chats: 0, seenShares: 0, unknownShares: 0, albums: 0, saved: 0, failed: 0, skipped: 0 };
	const issue = (kind: SyncIssue, count = 1) => {
		if (!count) return;
		progress.issues = { ...progress.issues, [kind]: (progress.issues?.[kind] ?? 0) + count };
	};
	const update = () => { if (valid()) report({ ...progress }); };
	const inbox = new Set<number>();
	const chats = new Set<string>();
	const albums = new Set<string>();
	const seenShareIds = new Set<string>();
	let page: number | null = 1;
	while (page !== null && page > 0 && !inbox.has(page) && valid()) {
		inbox.add(page);
		const group = await getConversations({ page });
		if (!valid()) break;
		page = group.nextPage;
		for (const { data } of group.entries) {
			if (!valid()) return progress;
			const id = data.conversationId;
			if (!id || chats.has(id)) continue;
			chats.add(id);
			const cursors = new Set<string>();
			let cursor: string | undefined;
			try {
				while (valid()) {
					const batch = await getConversationMessages({ conversationId: id, pageKey: cursor });
					if (!valid()) return progress;
					const peer = batch.profile.profileId;
					const incoming = batch.messages.filter((msg) => msg.conversationId === id && msg.senderId === peer && peer !== me);
					const shares = incoming.filter((msg) => msg.unsent || msg.type === "Album" || msg.type === "ExpiringAlbum" || msg.type === "ExpiringAlbumV2");
					for (const msg of incoming) {
						const unrecognized = msg.type === "Unknown" && "unrecognizedType" in msg && typeof msg.unrecognizedType === "string" && /^(Album|ExpiringAlbum(?:V2)?)$/.test(msg.unrecognizedType);
						const recognized = !msg.unsent && (msg.type === "Album" || msg.type === "ExpiringAlbum" || msg.type === "ExpiringAlbumV2");
						if (!recognized && !unrecognized) continue;
						const identity = id + "/" + msg.messageId;
						if (seenShareIds.has(identity)) continue;
						seenShareIds.add(identity);
						if (unrecognized) { progress.unknownShares++; issue("unrecognized"); }
						else progress.seenShares++;
					}
					if (shares.length) rememberShares(shares, batch.profile.name || data.name || "Profile");
					for (const msg of shares) {
						if (!valid()) return progress;
						if (msg.type !== "Album" && msg.type !== "ExpiringAlbum" && msg.type !== "ExpiringAlbumV2") continue;
						const key = peer + "/" + msg.body.albumId;
						if (albums.has(key)) continue;
						const ref = reference(msg, true);
						if (!ref || ref.owner !== peer) { progress.skipped++; issue(explainExclusion(msg)); continue; }
						progress.albums++;
						update();
						let phase: SyncIssue = "verify";
						try {
							const checked = await verifyShare(ref, valid);
							if (!valid()) return progress;
							if (!checked) { progress.skipped++; issue("verify"); continue; }
							phase = "media";
							const slides = allowedMedia(await loadAlbumSlides(ref.albumId, ref.owner), ref);
							if (!valid()) return progress;
							if (!slides.length) { progress.skipped++; issue("media"); continue; }
							phase = "write";
							albums.add(key);
							const result = await saveAlbum(ref, slides, valid);
							progress.saved += result.saved;
							progress.failed += result.failed;
							issue("write", result.failed);
						} catch (error) {
							if (stopOn(error)) throw error;
							progress.failed++;
							issue(phase);
						}
						update();
					}
					cursor = batch.messages.at(-1)?.messageId;
					if (!cursor || cursors.has(cursor)) break;
					cursors.add(cursor);
				}
			} catch (error) {
				if (stopOn(error)) throw error;
				progress.failed++;
				issue("history");
			}
			progress.chats++;
			update();
		}
	}
	return progress;
}
