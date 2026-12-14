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
	["ONE_HOUR", "The sender’s current share has a time limit."],
	["ONCE", "View-once albums cannot be saved."],
	["UNKNOWN", "The server did not confirm whether this share has a time limit."],
])("manual save rejects a fresh %s grant before downloading", async (expirationType, reason) => {
	env.one.mockResolvedValue({ message: { ...msg, body: { ...msg.body, expirationType } } });
	expect(await saveFromViewer(ref, yes)).toBe(reason);
	expect(env.album).not.toHaveBeenCalled();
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
