// @vitest-environment jsdom
import { beforeEach, describe, expect, it, vi } from "vitest";
import { albumCards, openVerified, replyToAlbum, syncAll } from "#lib/chat/album-library.ts";
import { allowedMedia, saveAlbum, verifyShare } from "#lib/chat/album-sync.ts";
import { apiResponseMessageSchema } from "#lib/model/messaging/messages.ts";
import { clearOpenedAlbums, openedAlbums, type OpenedAlbum } from "#lib/chat/opened-albums.ts";

const env = vi.hoisted(() => ({
	me: 42, covered: false, invoke: vi.fn(), album: vi.fn(), one: vi.fn(), fresh: vi.fn(),
	inbox: vi.fn(), batch: vi.fn(), send: vi.fn(),
}));
vi.mock("@tauri-apps/api/core", () => ({
	invoke: env.invoke,
	convertFileSrc: (path: string, scheme: string) => scheme + "://localhost/" + path,
}));
vi.mock("#lib/api/current-session.ts", () => ({ signedInProfileIdSnapshot: () => env.me }));
vi.mock("#lib/components/mature-content/mature-content.ts", () => ({ matureContentCovered: () => env.covered }));
vi.mock("#lib/platform/os.ts", () => ({ currentPlatform: () => "ios" }));
vi.mock("#lib/api/messaging/albums.ts", () => ({ getAlbumContent: env.album }));
vi.mock("#lib/api/messaging/conversations.ts", () => ({ getConversations: env.inbox }));
vi.mock("#lib/api/messaging/messages.ts", () => ({
	getSingleMessage: env.one, refreshMessagesById: env.fresh, getConversationMessages: env.batch, sendMessage: env.send,
}));

const ref = { albumId: 8, owner: 7, messageId: "m", conversationId: "42:7" };
const history: OpenedAlbum = { ...ref, kind: "normal", sender: "Synthetic", cacheOwner: 7, timestamp: 91 };
const msg = {
	type: "Album", senderId: 7, messageId: "m", conversationId: "42:7", timestamp: 91, unsent: false,
	body: { ownerProfileId: 7, albumId: 8, isViewable: true, expiresAt: null, expirationType: "INDEFINITE" },
};
const photo = { url: "https://example.invalid/synthetic?Signature=not-persisted", contentId: 5,
	contentType: "image/jpeg", processing: false, remainingViews: -1, thumbUrl: "https://example.invalid/t" };
const video = { ...photo, contentId: 6, contentType: "VIDEO", url: "https://example.invalid/movie" };
const album = { albumId: 8, profileId: 7, albumViewable: true, content: [
	photo, video, { ...photo, contentId: 7, remainingViews: 1 }, { ...photo, contentId: 8, processing: true },
] };
const yes = () => true;

beforeEach(() => {
	vi.resetAllMocks();
	env.me = 42;
	env.covered = false;
	clearOpenedAlbums();
	env.one.mockResolvedValue({ message: msg });
	env.fresh.mockResolvedValue({ messages: [] });
	env.album.mockResolvedValue(album);
	env.invoke.mockResolvedValue(0);
});

describe("verified gallery", () => {
	it("keeps an earlier saved share when a later message cannot be stored", () => {
		expect(albumCards([history, { ...history, kind: "once", timestamp: 99, cacheOwner: undefined }])).toHaveLength(1);
		expect(albumCards([history, { ...history, kind: "once", timestamp: 120, messageId: "once", cacheOwner: 7 }])[0]).toMatchObject({ messageId: "once", owner: 7 });
		expect(albumCards([history, { ...history, timestamp: 101 }])).toHaveLength(1);
		expect(albumCards([{ ...history, owner: 55 }])).toEqual([]);
	});
	it.each([
		{ unsent: true }, { senderId: 9 }, { messageId: "wrong" },
		{ conversationId: "elsewhere" },
		{ body: { ...msg.body, isViewable: false } }, { body: { ...msg.body, albumId: 11 } },
	])("rejects stale or locked source %j", async (change) => {
		env.one.mockResolvedValue({ message: { ...msg, ...change } });
		expect(await openVerified(ref, yes)).toBeUndefined();
		expect(env.album).not.toHaveBeenCalled();
		expect(env.invoke).not.toHaveBeenCalled();
	});
	it.each([
		{ type: "ExpiringAlbumV2", body: { ...msg.body, expirationType: "ONCE" } },
		{ body: { ...msg.body, expirationType: "ONCE" } },
		{ body: { ...msg.body, expirationType: "ONE_HOUR" } },
		{ body: { ...msg.body, expirationType: "UNKNOWN" } },
		{ body: { ...msg.body, expiresAt: 1893456000000 } },
		{ body: { ...msg.body, ownerProfileId: null } },
	])("saves every album type %j", async (change) => {
		env.one.mockResolvedValue({ message: { ...msg, ...change } });
		expect((await openVerified(ref, yes))?.slides.map((s) => s.contentId)).toEqual([5, 6, 7]);
	});
	it("fails closed on unsafe identifiers or visibility settings", async () => {
		await verifyShare({ ...ref, messageId: "../other" }, yes);
		env.covered = true;
		await openVerified(ref, yes);
		expect(env.one).not.toHaveBeenCalled();
	});
	it("rejects a denied album, a mismatched identity, and a changed account mid-query", async () => {
		for (const change of [{ albumViewable: false }, { albumId: 10 }, { profileId: 9 }]) {
			env.album.mockResolvedValueOnce({ ...album, ...change });
			expect(await openVerified(ref, yes)).toBeUndefined();
		}
		env.one.mockImplementationOnce(async () => { env.me = 11; return { message: msg }; });
		expect(await openVerified(ref, yes)).toBeUndefined();
		expect(env.invoke).not.toHaveBeenCalled();
	});
	it("saves photos, videos, and view-limited files, skipping only processing", async () => {
		const value = await openVerified(ref, yes);
		expect(value?.slides.map((s) => s.contentId)).toEqual([5, 6, 7]);
		expect(value?.slides[1]?.url).toMatch(/^ogmedia:\/\/localhost\/v/);
		env.invoke.mockResolvedValueOnce(0).mockResolvedValueOnce(2097152).mockResolvedValueOnce(0).mockResolvedValue(0);
		const files = value!.slides;
		await expect(saveAlbum(ref, files, yes)).resolves.toEqual({ eligible: 3, saved: 3, failed: 0 });
		expect(env.invoke.mock.calls.map(([name, args]) => [name, args.offset])).toEqual([
			["cache_album_block", 0], ["cache_album_block", 0], ["cache_album_block", 2097152], ["cache_album_block", 0],
		]);
		expect(allowedMedia(files, { ...ref, owner: 99 })).toEqual([]);
		const retried = { ...files[0]!, url: files[0]!.url + "&retry=1" };
		expect(allowedMedia([retried], ref)).toHaveLength(1);
		for (const extra of ["&retry=x", "&album=42.7.8.5", "&unknown=x", "&retry=1&retry=2"]) {
			expect(allowedMedia([{ ...retried, url: files[0]!.url + extra }], ref)).toEqual([]);
		}
		await saveAlbum(ref, [retried], yes);
		expect(env.invoke).toHaveBeenLastCalledWith("cache_album_block", {src: files[0]!.url, offset: 0});
		expect(JSON.stringify(localStorage)).not.toContain("not-persisted");
		expect(JSON.stringify(localStorage)).not.toContain("ogmedia");
	});
	it("stops on cancellation and does not claim incomplete media as saved", async () => {
		const files = (await openVerified(ref, yes))!.slides;
		let active = true;
		env.invoke.mockImplementationOnce(async () => { active = false; return 2097152; });
		expect((await saveAlbum(ref, files, () => active)).saved).toBe(0);
		expect(env.invoke).toHaveBeenCalledTimes(1);
		env.invoke.mockRejectedValueOnce("storage").mockResolvedValueOnce(2).mockRejectedValue("storage");
		expect(await saveAlbum(ref, files, yes)).toEqual({ eligible: 3, saved: 0, failed: 3 });
	});
	it("scans older pages once, avoids duplicate chats and does not persist chat text", async () => {
		const entry = { data: { conversationId: ref.conversationId, name: "Synthetic" } };
		env.inbox.mockResolvedValueOnce({ entries: [entry], nextPage: 2 }).mockResolvedValue({ entries: [entry], nextPage: 1 });
		const profile = { profileId: 7, name: "Synthetic" };
		env.batch.mockResolvedValueOnce({ profile, messages: [{ ...msg, type: "Text", body: { text: "private-synthetic" }, messageId: "next" }] })
			.mockResolvedValue({ profile, messages: [msg] });
		expect(await syncAll(yes, vi.fn())).toEqual({ chats: 1, seenShares: 1, unknownShares: 0, albums: 1, saved: 3, failed: 0, skipped: 0 });
		expect(env.batch).toHaveBeenCalledTimes(3);
		expect(env.inbox).toHaveBeenCalledTimes(2);
		expect(openedAlbums()).toHaveLength(1);
		expect(JSON.stringify(localStorage)).not.toContain("private-synthetic");
	});
	it("only sends a requested reply to the fresh owner's selected slide", async () => {
		const slide = (await openVerified(ref, yes))!.slides[1]!;
		expect(env.send).not.toHaveBeenCalled();
		expect(await replyToAlbum(ref, slide, "Hello", yes)).toBe(true);
		expect(env.send).toHaveBeenCalledExactlyOnceWith({
			toUserId: 7, message: { type: "AlbumContentReply", body: { albumId: 8, albumContentId: 6, albumContentReply: "Hello" } },
		});
		env.one.mockResolvedValue({ message: { ...msg, unsent: true } });
		expect(await replyToAlbum(ref, slide, "Hello", yes)).toBe(false);
		expect(env.send).toHaveBeenCalledTimes(1);
	});
});

it("does not let a restricted or rejected share suppress a different valid grant", async () => {
	env.inbox.mockResolvedValue({ entries: [{ data: { conversationId: ref.conversationId, name: "Synthetic" } }], nextPage: null });
	const profile = { profileId: 7, name: "Synthetic" };
	const once = { ...msg, type: "ExpiringAlbumV2", messageId: "once", body: { ...msg.body, expirationType: "ONCE" } };
	const stale = { ...msg, messageId: "stale" };
	env.batch.mockResolvedValueOnce({ profile, messages: [once, stale, msg] }).mockResolvedValue({ profile, messages: [] });
	env.one.mockResolvedValueOnce({ message: { ...stale, unsent: true } }).mockResolvedValue({ message: msg });
	const result = await syncAll(yes, vi.fn());
	expect(result.saved).toBe(3);
	expect(result.skipped).toBe(2);
	expect(env.album).toHaveBeenCalledOnce();
});

it.each([undefined, ""])("finds and saves ordinary photos when the API omits preview hints (%s)", async (coverUrl) => {
	const parsed = apiResponseMessageSchema.parse({ ...msg, body: { ...msg.body, coverUrl, expirationType: 0 } });
	expect(parsed.type).toBe("Album");
	env.inbox.mockResolvedValue({ entries: [{ data: { conversationId: ref.conversationId, name: "Synthetic" } }], nextPage: null });
	env.batch.mockResolvedValueOnce({ profile: { profileId: 7 }, messages: [parsed] }).mockResolvedValue({ profile: { profileId: 7 }, messages: [] });
	env.one.mockResolvedValue({ message: parsed });
	expect(await syncAll(yes, vi.fn())).toMatchObject({ chats: 1, albums: 1, saved: 3, failed: 0 });
});

it.each([
	{ isViewable: undefined },
	{ isViewable: false },
	{ ownerProfileId: 99 },
])("does not grant a share from tolerant preview decoding: %j", async (change) => {
	const parsed = apiResponseMessageSchema.parse({ ...msg, body: { ...msg.body, ...change } });
	env.one.mockResolvedValue({ message: parsed });
	expect(await openVerified(ref, yes)).toBeUndefined();
	expect(env.invoke).not.toHaveBeenCalled();
});

it("reports whether sync stopped at history, access, eligible files, or storage without exposing URLs", async () => {
	const profiles = [{ conversationId: "42:broken" }, { conversationId: ref.conversationId }];
	env.inbox.mockResolvedValue({ entries: profiles.map((data) => ({ data })), nextPage: null });
	const profile = { profileId: 7, name: "Synthetic" };
	const first = { ...msg, messageId: "verify" };
	const second = { ...msg, messageId: "media" };
	env.batch.mockRejectedValueOnce(new Error("private-error-details"))
		.mockResolvedValueOnce({ profile, messages: [first, second, msg] })
		.mockResolvedValue({ profile, messages: [] });
	env.one.mockResolvedValueOnce({ message: { ...first, unsent: true } })
		.mockResolvedValueOnce({ message: second })
		.mockResolvedValue({ message: msg });
	env.album.mockResolvedValueOnce({ ...album, content: [] }).mockResolvedValue(album);
	env.invoke.mockRejectedValue("private-storage-details");
	const result = await syncAll(yes, vi.fn());
	expect(result).toMatchObject({
		chats: 2, saved: 0, skipped: 2, failed: 4,
		issues: { history: 1, verify: 1, media: 1, write: 3 },
	});
	expect(JSON.stringify(result)).not.toContain("private");
});

it("explains the zero-eligible result without attempting to download a restricted album", async () => {
	env.inbox.mockResolvedValue({ entries: [{ data: { conversationId: ref.conversationId } }], nextPage: null });
	const profile = { profileId: 7, name: "Synthetic" };
	const make = (type: string, body: Partial<typeof msg.body>, id: number) => apiResponseMessageSchema.parse({
		...msg, type, messageId: String(id), body: { ...msg.body, ...body, albumId: id },
	});
	env.batch.mockResolvedValueOnce({ profile, messages: [
		make("Album", { expirationType: "ONCE" }, 1),
		make("ExpiringAlbumV2", { expirationType: "ONE_HOUR" }, 2),
		make("ExpiringAlbum", { expirationType: "UNKNOWN" }, 3),
		make("Album", { isViewable: false }, 4),
		make("Album", { ownerProfileId: 99 }, 5),
	] }).mockResolvedValue({ profile, messages: [] });
	expect(await syncAll(yes, vi.fn())).toMatchObject({
		chats: 1, seenShares: 5, albums: 4, saved: 0, skipped: 5,
		issues: { verify: 4, owner: 1 },
	});
	expect(env.one).toHaveBeenCalledTimes(4);
	expect(env.invoke).not.toHaveBeenCalled();
});

it.each([true, false])("checks fresh album access when chat history marks an ordinary share unavailable (%s)", async (liveAccess) => {
	env.inbox.mockResolvedValue({ entries: [{ data: { conversationId: ref.conversationId } }], nextPage: null });
	const stale = { ...msg, body: { ...msg.body, isViewable: false } };
	env.batch.mockResolvedValueOnce({ profile: { profileId: 7 }, messages: [stale] })
		.mockResolvedValue({ profile: { profileId: 7 }, messages: [] });
	env.one.mockResolvedValue({ message: liveAccess ? msg : stale });
	const result = await syncAll(yes, vi.fn());
	expect(result.saved).toBe(liveAccess ? 3 : 0);
	expect(result.skipped).toBe(liveAccess ? 0 : 1);
	if (!liveAccess) {
		expect(env.album).not.toHaveBeenCalled();
		expect(env.invoke).not.toHaveBeenCalled();
	}
});

it("rechecks an unrecognized legacy reply using fresh chat data for the exact same album grant", async () => {
	const unknown = { ...msg, type: "Unknown", body: undefined };
	env.one.mockResolvedValue({ message: unknown });
	env.fresh.mockResolvedValue({ messages: [msg] });
	const result = await openVerified(ref, yes);
	expect(result?.slides).toHaveLength(3);
	expect(env.fresh).toHaveBeenCalledExactlyOnceWith({
		conversationId: ref.conversationId, messageIds: [ref.messageId],
	});
});
it.each([
	{ ...msg, unsent: true },
	{ ...msg, body: { ...msg.body, isViewable: false } },
	{ ...msg, type: "Unknown", senderId: 9 },
	{ ...msg, type: "Unknown", messageId: "wrong" },
])("does not retry a denial or mismatched message", async (legacy) => {
	env.one.mockResolvedValue({ message: legacy });
	env.fresh.mockResolvedValue({ messages: [msg] });
	expect(await openVerified(ref, yes)).toBeUndefined();
	expect(env.fresh).not.toHaveBeenCalled();
	expect(env.album).not.toHaveBeenCalled();
});
it.each([
	[],
	[{ ...msg, body: { ...msg.body, isViewable: false } }],
	[{ ...msg, messageId: "different" }],
	[{ ...msg, unsent: true }],
].map((result) => [result] as const))("never grants access from a missing, restricted or unrelated refresh (%j)", async (messages) => {
	env.one.mockResolvedValue({ message: { ...msg, type: "Unknown" } });
	env.fresh.mockResolvedValue({ messages });
	expect(await openVerified(ref, yes)).toBeUndefined();
	expect(env.album).not.toHaveBeenCalled();
});

it.each(["ExpiringAlbum", "ExpiringAlbumV2"])("saves when a legacy-labelled message now has a live indefinite grant: %s", async (type) => {
	const legacy = apiResponseMessageSchema.parse({ ...msg, type, body: { ...msg.body, viewableUntil: null } });
	env.inbox.mockResolvedValue({ entries: [{ data: { conversationId: ref.conversationId } }], nextPage: null });
	env.batch.mockResolvedValueOnce({ profile: { profileId: 7 }, messages: [legacy] })
		.mockResolvedValue({ profile: { profileId: 7 }, messages: [] });
	env.one.mockResolvedValue({ message: legacy });
	expect(await syncAll(yes, vi.fn())).toMatchObject({ albums: 1, saved: 3, skipped: 0 });
	expect(albumCards(openedAlbums())).toHaveLength(1);
});
it.each([
	{ isViewable: false },
])("does not save a legacy album that is locked: %j", async (change) => {
	env.one.mockResolvedValue({ message: apiResponseMessageSchema.parse({ ...msg, type: "ExpiringAlbumV2", body: { ...msg.body, ...change } }) });
	expect(await openVerified(ref, yes)).toBeUndefined();
	expect(env.invoke).not.toHaveBeenCalled();
});
it.each([
	{ ownerProfileId: null }, { expiresAt: 0 }, { viewableUntil: 0 }, { viewableUntil: 1893456000000 },
	{ expirationType: "ONCE" }, { expirationType: null }, { expirationType: "UNKNOWN" },
])("saves a legacy album of any duration when it can still be opened: %j", async (change) => {
	env.one.mockResolvedValue({ message: apiResponseMessageSchema.parse({ ...msg, type: "ExpiringAlbumV2", body: { ...msg.body, ...change } }) });
	expect((await openVerified(ref, yes))?.slides.map((s) => s.contentId)).toEqual([5, 6, 7]);
});
