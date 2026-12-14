from pathlib import Path
import sys
for root in map(Path, sys.argv[1:]):
    p = root / "src/lib/components/album/AlbumPreview.svelte"
    s = p.read_text(encoding="utf-8")
    old = "loadAlbumSlides(albumId, undefined, cacheShare?.owner)\n\t\t\t.then"
    new = "const loading = cacheShare ? loadAlbumSlides(albumId, undefined, cacheShare.owner) : loadAlbumSlides(albumId);\n\t\tloading\n\t\t\t.then"
    assert s.count(old) == 1
    p.write_text(s.replace(old, new), encoding="utf-8", newline="\n")
    p = root / "src/lib/chat/album-cache.test.ts"
    s = p.read_text(encoding="utf-8")
    s = s.replace("keeps the last opened share first after a scan and confirms the loaded photo locally", "keeps the last opened share first without saving on viewer load")
    a = s.index("\t\tconst cacheOwner = persistentOwner(share);")
    z = s.index("\n\t});", a)
    s = s[:a] + '''		api.getAlbumContent.mockResolvedValueOnce({
			...album, albumViewable: true,
			content: [{ ...item, contentType: "PHOTO", remainingViews: -1 }],
		});
		const saveRef = { owner: 5, albumId: 8, conversationId: "thread", messageId: "old" };
		const slides = await loadAlbumSlides(8, undefined, saveRef.owner);
		expect(slides).toHaveLength(1);
		expect(slides[0]?.url).not.toContain("?album=");
		const on = vi.fn();
		const registerElement = vi.fn();
		viewer.openLightbox.mockImplementationOnce(({ configure }) =>
			configure({ on, pswp: { ui: { registerElement } } }),
		);
		await openAlbumLightbox({ albumId: 8, slides, saveRef, signal: new AbortController().signal, onClosed: vi.fn() });
		on.mock.calls.find(([name]) => name === "uiRegister")?.[1]();
		expect(registerElement).toHaveBeenCalledWith(expect.objectContaining({ name: "save-album", html: "Save", appendTo: "bar" }));
		expect(on.mock.calls.some(([name]) => name === "loadComplete")).toBe(false);
		expect(native.invoke).not.toHaveBeenCalled();''' + s[z:]
    s = s.replace("\n\tlastAlbumAttempt,", "").replace("lastAlbumAttempt, ", "")
    p.write_text(s, encoding="utf-8", newline="\n")
