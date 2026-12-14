from pathlib import Path
import sys
p = Path(sys.argv[1]) / "src/lib/components/album/album-library.test.ts"
s = p.read_text(encoding="utf-8")
if "manual save rechecks an album" not in s:
    old = "import { allowedMedia, saveAlbum, verifyShare }"
    assert s.count(old) == 1
    s = s.replace(old, 'import { saveFromViewer } from "./album-lightbox.ts";\nimport { allowedMedia, manualReference, saveAlbum, verifyShare }')
    s += '''
it("manual save rechecks an album rejected by stale chat metadata", async () => {
	const old = apiResponseMessageSchema.parse({ ...msg, body: { ...msg.body, expirationType: "ONE_HOUR" } });
	const opened = manualReference(old);
	expect(opened).toEqual(ref);
	expect(env.invoke).not.toHaveBeenCalled();
	expect(await saveFromViewer(opened!, yes)).toBe("Saved 2 of 3 files. Some files were unavailable.");
	expect(env.one).toHaveBeenCalledTimes(2);
	expect(env.invoke.mock.calls.map(([name]) => name)).toEqual(["cache_album_block", "cache_album_block"]);
});

it.each([
	["TEN_MINUTES", "This album has a 10-minute sharing limit."],
	["ONE_HOUR", "This album has a 1-hour sharing limit."],
	["ONE_DAY", "This album has a 24-hour sharing limit."],
	["ONCE", "View-once albums cannot be saved."],
	["UNKNOWN", "The server did not confirm whether this share has a time limit."],
])("manual save rejects a fresh %s grant before downloading", async (expirationType, reason) => {
	env.one.mockResolvedValue({ message: { ...msg, body: { ...msg.body, expirationType } } });
	expect(await saveFromViewer(ref, yes)).toBe(reason);
	expect(env.fresh).not.toHaveBeenCalled();
	expect(env.album).not.toHaveBeenCalled();
	expect(env.invoke).not.toHaveBeenCalled();
});

it.each([
	{ expirationType: null, expiresAt: 0 },
	{ expirationType: null, viewableUntil: 0 },
	{ expirationType: "INDEFINITE", expiresAt: 0, viewableUntil: 0 },
])("resolves a zero expiry only with a confirmed indefinite share: %j", async (change) => {
	env.one.mockResolvedValue({ message: { ...msg, body: { ...msg.body, ...change } } });
	env.fresh.mockResolvedValue({ messages: [msg] });
	expect(await saveFromViewer(ref, yes)).toMatch(/^Saved 2 of 3/);
	expect(env.fresh).toHaveBeenCalledWith({ conversationId: ref.conversationId, messageIds: [ref.messageId] });
	expect(env.invoke).toHaveBeenCalledTimes(2);
	expect(albumCards(openedAlbums())).toHaveLength(1);
});

it.each([
	{ body: { ...msg.body, expirationType: null } },
	{ body: { ...msg.body, viewableUntil: 0 } },
	{ body: { ...msg.body, expirationType: "ONCE" } },
	{ body: { ...msg.body, expirationType: "ONE_HOUR" } },
	{ body: { ...msg.body, isViewable: false } },
	{ body: { ...msg.body, ownerProfileId: 88 } },
	{ body: { ...msg.body, albumId: 88 } },
	{ messageId: "other" }, { conversationId: "other" }, { senderId: 88 }, { unsent: true },
])("does not resolve a zero expiry from inconsistent refresh data: %j", async (change) => {
	env.one.mockResolvedValue({ message: { ...msg, body: { ...msg.body, expirationType: null, expiresAt: 0 } } });
	env.fresh.mockResolvedValue({ messages: [{ ...msg, ...change }] });
	expect(await saveFromViewer(ref, yes)).not.toMatch(/^Saved/);
	expect(env.fresh).toHaveBeenCalledOnce();
	expect(env.album).not.toHaveBeenCalled();
	expect(env.invoke).not.toHaveBeenCalled();
});

it("reports an unresolved zero date separately from a real timer", async () => {
	env.one.mockResolvedValue({ message: { ...msg, body: { ...msg.body, expirationType: null, viewableUntil: 0 } } });
	expect(await saveFromViewer(ref, yes)).toContain("zero expiry date");
	expect(env.invoke).not.toHaveBeenCalled();
});

it("shows the expiry time when the server supplies a date without a duration", async () => {
	const when = Date.now() + 3600000;
	env.one.mockResolvedValue({ message: { ...msg, body: { ...msg.body, expirationType: null, expiresAt: when, viewableUntil: 0 } } });
	expect(await saveFromViewer(ref, yes)).toContain(new Date(when).toLocaleString());
	expect(env.fresh).not.toHaveBeenCalled();
	expect(env.invoke).not.toHaveBeenCalled();
});

it("manual save stops if access is revoked while an album is loading", async () => {
	env.one.mockResolvedValueOnce({ message: msg }).mockResolvedValueOnce({ message: { ...msg, unsent: true } });
	expect(await saveFromViewer(ref, yes)).toMatch(/^Nothing saved/);
	expect(env.invoke).not.toHaveBeenCalled();
});
'''
    s += '''
it.each(["HEIC", "avif", "application/octet-stream", "image/jpeg; charset=binary", "m4v", "MP4; codecs=avc1"])("saves verified files with a nonstandard type label %s", async (contentType) => {
	env.album.mockResolvedValue({ ...album, content: [{ ...photo, contentType }] });
	expect(await saveFromViewer(ref, yes)).toBe("Saved 1 file.");
	const scheme = /^(m4v|MP4)/.test(contentType) ? "v" : "i";
	expect(env.invoke).toHaveBeenCalledExactlyOnceWith("cache_album_block", {
		src: expect.stringContaining("ogmedia://localhost/" + scheme), offset: 0,
	});
});

it("reports the transfer result to Albums after the viewer closes", async () => {
	const { lastAlbumAttempt, watchAlbumSaves, trackAlbumSave } = await import("#lib/chat/album-cache.ts");
	const notify = vi.fn();
	const unwatch = watchAlbumSaves(notify);
	let complete!: (result: string) => void;
	const saving = trackAlbumSave(ref.albumId, new Promise<string>((done) => { complete = done; }));
	expect((await lastAlbumAttempt())?.status).toBe("Saving album…");
	complete("Saved 2 files.");
	await saving;
	expect((await lastAlbumAttempt())?.saved).toBe(true);
	expect(notify).toHaveBeenCalledOnce();
	unwatch();
	await trackAlbumSave(ref.albumId, Promise.resolve("Nothing saved."));
	expect(notify).toHaveBeenCalledOnce();
});
'''
    p.write_text(s, encoding="utf-8", newline="\n")
