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
    p.write_text(s, encoding="utf-8", newline="\n")
