from pathlib import Path
import sys, re

root = Path(sys.argv[1])
edits = {}

def modify(file, fn):
    p = root / file
    original = p.read_text(encoding="utf-8")
    revised = fn(original)
    if revised == original:
        raise RuntimeError("Missing anchors: " + file)
    edits[p] = revised

def swap(s, old, new):
    if s.count(old) != 1:
        raise RuntimeError(f"Expected exact anchor: {old[:100]!r}")
    return s.replace(old, new, 1)

def sync(s):
    s = swap(s, "albumCandidateOwner, isAlbumShare", "albumCandidateOwner, albumDuration, durationNotice, isAlbumShare, needsDurationRefresh")
    a = s.index("// Never use history")
    b = s.index("export function allowedMedia", a)
    return s[:a] + '''// A displayed message supplies identity only, not permission to save.
export function manualReference(message?: ApiResponseMessage): ShareRef | undefined {
	if (!isAlbumShare(message) || message.unsent) return;
	const me = signedInProfileIdSnapshot();
	const owner = message.senderId;
	if (me === null || owner === me || !Number.isSafeInteger(owner) || owner <= 0) return;
	return { owner, conversationId: message.conversationId, messageId: message.messageId, albumId: message.body.albumId };
}

type ShareCheck =
	| { ok: true; message: Extract<ApiResponseMessage, { type: "Album" | "ExpiringAlbum" | "ExpiringAlbumV2" }> }
	| { ok: false; reason: "unverified" | "locked" | "timed" | "once" | "unknown"; notice?: string };

// A fresh match and the server's current grant are required. No chat data are logged.
export async function checkShare(ref: ShareRef, current: () => boolean, debug?: AlbumSaveDebug): Promise<ShareCheck> {
	const epoch = accountEpoch();
	const me = signedInProfileIdSnapshot();
	const valid = () => current() && isAccountEpochCurrent(epoch) && me !== null && me === signedInProfileIdSnapshot();
	const pathPart = (s: string) => s.length > 0 && s.length <= 200 && !/[\\\\/?#%\\s]/.test(s) && s !== "." && s !== "..";
	const unverified = { ok: false, reason: "unverified" } as const;
	if (!valid() || !pathPart(ref.conversationId) || !pathPart(ref.messageId)) return unverified;
	const { conversationId, messageId } = ref;
	debug?.step("Read message");
	let { message } = await getSingleMessage({ conversationId, messageId });
	const matches = (candidate: ApiResponseMessage) =>
		candidate.conversationId === conversationId && candidate.messageId === messageId && candidate.senderId === ref.owner;
	if (!valid()) return unverified;
	if (!matches(message)) {
		debug?.step("Message mismatch");
		return unverified;
	}
	debug?.message(message, ref);
	const dateNotice = !message.unsent && isAlbumShare(message) && message.body.albumId === ref.albumId
		&& message.body.ownerProfileId === ref.owner && message.body.isViewable && needsDurationRefresh(message)
		? durationNotice(message) : undefined;
	const unresolved = dateNotice ? { ok: false, reason: "unknown", notice: dateNotice } as const : unverified;
	if (!message.unsent && (message.type === "Unknown" || dateNotice)) {
		if (dateNotice) rememberShares([message], "Profile");
		debug?.step("Refresh");
		const { messages } = await refreshMessagesById({ conversationId, messageIds: [messageId] });
		if (!valid()) return unresolved;
		if (messages.length !== 1 || !messages[0] || !matches(messages[0])) {
			debug?.step(messages.length === 1 ? "Message mismatch" : "No unique match");
			return unresolved;
		}
		message = messages[0];
		debug?.message(message, ref);
	}
	if (message.unsent) {
		rememberShares([message], "Profile");
		return { ok: false, reason: "locked" };
	}
	if (!isAlbumShare(message) || message.body.albumId !== ref.albumId) return unverified;
	if (!message.body.isViewable || message.body.ownerProfileId === null) {
		rememberShares([message], "Profile");
		return { ok: false, reason: "locked" };
	}
	if (message.body.ownerProfileId !== ref.owner) return unverified;
	const duration = albumDuration(message);
	// A second response with missing fields cannot resolve an ambiguous date.
	if (dateNotice && duration === "normal" && message.body.expirationType !== "INDEFINITE") return unresolved;
	rememberShares([message], "Profile");
	if (duration !== "normal") return { ok: false, reason: duration, notice: durationNotice(message) };
	return persistentOwner(message) === ref.owner ? { ok: true, message } : unverified;
}

export async function verifyShare(ref: ShareRef, current: () => boolean, debug?: AlbumSaveDebug) {
	const checked = await checkShare(ref, current, debug);
	debug?.decision(checked.ok ? "ok" : checked.reason);
	return checked.ok ? checked.message : undefined;
}

''' + s[b:]

def msg(s):
    s = swap(s, 'import { reference }', 'import { manualReference }')
    s = swap(s, '\timport { persistentOwner } from "#lib/chat/album-cache.ts";\n', '')
    return swap(s, '\t\tcacheOwner={persistentOwner(original)}\n\t\tcacheShare={reference(original)}', '\t\tcacheShare={manualReference(original)}')

def preview(s):
    s = swap(s, 'import { hasAlbumDisk, saveAlbum, verifyShare, type ShareRef }', 'import { hasAlbumDisk, type ShareRef }')
    s = swap(s, '\n\t\tcacheOwner,\n', '\n')
    s = swap(s, '\t\tcacheOwner?: number;\n', '')
    a = s.index("\t\tconst source = cacheShare;")
    b = s.index("\n\t\t\t.then((slides)", a)
    s = s[:a] + "\t\tconst epoch = accountEpoch();\n\t\tloadAlbumSlides(albumId, undefined, cacheShare?.owner)" + s[b:]
    s = swap(s, 'if (controller.signal.aborted) return;\n\t\t\t\tif (source && hasAlbumDisk() && active()) void saveAlbum(source, slides, active);', 'if (controller.signal.aborted || !isAccountEpochCurrent(epoch)) return;')
    return swap(s, '\t\t\tcacheOwner,\n', '\t\t\tsaveRef: cacheShare && hasAlbumDisk() ? cacheShare : undefined,\n')

def lightbox(s):
    s = swap(s, 'albumMediaUrl, confirmPhoto, reportAlbumItems', 'albumMediaUrl, reportAlbumItems, trackAlbumSave')
    s = swap(s, 'import { mount } from "svelte";', '''import { mount } from "svelte";
import { allowedMedia, checkShare, saveAlbum, type ShareRef } from "#lib/chat/album-sync.ts";
import { AlbumSaveDebug, createSavePanel } from "#lib/chat/album-save-debug.ts";
import { matureContentCovered } from "#lib/components/mature-content/mature-content.ts";''')
    s = swap(s, 'async function loadAlbumSlides(albumId: number, cacheOwner?: number)', 'async function loadAlbumSlides(albumId: number, cacheOwner?: number, viewOwner?: number)')
    s = swap(s, 'const cached = cacheOwner === undefined ?', 'const cached = cacheOwner === undefined && viewOwner === undefined ?')
    s = swap(s, 'const album = await getAlbumContent(albumId);', 'const album = await getAlbumContent(albumId);\n\tif (viewOwner !== undefined && (!album.albumViewable || album.profileId !== viewOwner || album.albumId !== albumId || !isAccountEpochCurrent(epoch) || forgetCountOf(albumId) !== forgetCount)) return [];')
    s = swap(s, 'if (cacheOwner === undefined && !forgottenMeanwhile', 'if (cacheOwner === undefined && viewOwner === undefined && !forgottenMeanwhile')
    s = swap(s, 'return await loadAlbumSlides(albumId, cacheOwner);', 'return await loadAlbumSlides(albumId, cacheOwner, viewOwner);')
    s = swap(s, 'function albumPhotoRenewal({\n\talbumId,\n\tcacheOwner,', 'function albumPhotoRenewal({\n\talbumId,\n\tcacheOwner,\n\tviewOwner,')
    s = swap(s, '\titems: LightboxItem[];\n\tcacheOwner?: number;', '\titems: LightboxItem[];\n\tcacheOwner?: number;\n\tviewOwner?: number;')
    anchor = 'export function openAlbumLightbox({'
    s = swap(s, anchor, '''// Preview URLs are always untagged. Only a user click can start a disk write.
export async function saveFromViewer(ref: ShareRef, active: () => boolean, debug?: AlbumSaveDebug): Promise<string> {
	try {
		debug?.step("Check");
		const checked = await checkShare(ref, active, debug);
		debug?.decision(checked.ok ? "ok" : checked.reason);
		if (!active()) return "";
		if (!checked.ok) return checked.notice ?? {
			unverified: "Could not verify this album. Reopen the chat and try again.",
			locked: "The album is locked or access was removed.",
			timed: "This album has a time limit.",
			once: "View-once albums cannot be saved.",
			unknown: "The server did not confirm whether this share has a time limit.",
		}[checked.reason];
		debug?.step("Load album");
		const slides = await loadAlbumSlides(ref.albumId, ref.owner);
		if (!active()) return "";
		const eligible = allowedMedia(slides, ref).length;
		debug?.media(slides.length, eligible);
		if (!eligible) return "No files can be saved. They may be restricted or not ready.";
		debug?.step("Queue");
		const saved = await saveAlbum(ref, slides, active, debug);
		if (!active()) return "";
		debug?.finish(saved.saved, saved.failed);
		if (saved.saved === 0) return "Nothing saved. Access may have changed, or storage or the connection is unavailable.";
		return saved.failed || saved.saved < slides.length
			? `Saved ${saved.saved} of ${slides.length} files. Some files were unavailable.`
			: `Saved ${saved.saved} ${saved.saved === 1 ? "file" : "files"}.`;
	} catch {
		debug?.step("Request failed");
		return active() ? "Could not check or save this album. Try again online." : "";
	}
}

''' + anchor)
    s = swap(s, 'export function openAlbumLightbox({\n\talbumId,\n\tcacheOwner,', 'export function openAlbumLightbox({\n\talbumId,\n\tsaveRef,\n\tonSaved,')
    s = swap(s, '\talbumContentId?: number;\n\tcacheOwner?: number;', '\talbumContentId?: number;\n\tsaveRef?: ShareRef;\n\tonSaved?: () => void;')
    s = swap(s, 'const renew = albumPhotoRenewal({ albumId, slides, items, cacheOwner });', 'const renew = albumPhotoRenewal({ albumId, slides, items, viewOwner: saveRef?.owner });')
    a = s.index('\t\t\tif (cacheOwner !== undefined) {', s.index(anchor))
    b = s.index('\t\t\tlightbox.on("loadError"', a)
    return s[:a] + '''			if (saveRef) {
				const epoch = accountEpoch();
				let closed = false;
				lightbox.on("close", () => { closed = true; });
				lightbox.on("destroy", () => { closed = true; });
				const canSave = () => !document.hidden && !matureContentCovered() && isAccountEpochCurrent(epoch);
				const active = () => !closed && !signal.aborted && canSave();
				lightbox.on("uiRegister", () => lightbox.pswp?.ui?.registerElement({
					name: "save-album",
					order: 10,
					isButton: true,
					appendTo: "bar",
					title: "Save album",
					html: "Save",
					onInit: (button, pswp) => {
						button.style.cssText = "width:auto;min-width:52px;padding:0 10px;color:white;font-size:14px";
						button.setAttribute("data-pswp-interactive", "");
						if (!pswp.element) return;
						const panel = createSavePanel(pswp.element, active);
						pswp.on("destroy", () => {
							signal.removeEventListener("abort", panel.destroy);
							panel.destroy();
						});
						signal.addEventListener("abort", panel.destroy, { once: true });
						button.addEventListener("click", () => {
							if (!active() || !(button instanceof HTMLButtonElement) || button.disabled) return;
							button.disabled = true;
							button.textContent = "Saving…";
							const debug = new AlbumSaveDebug();
							panel.show("Checking current album access…");
							void trackAlbumSave(saveRef.albumId, saveFromViewer(saveRef, canSave, debug)).then((message) => {
								if (closed || signal.aborted) return;
								panel.show(message, debug);
								if (message.startsWith("Saved ")) onSaved?.();
							}).finally(() => {
								button.disabled = false;
								button.textContent = "Save";
							});
						});
					},
				}));
			}
''' + s[b:]

def gallery(s):
    for item in ['\timport DownloadSimpleIcon from "phosphor-svelte/lib/DownloadSimpleIcon";\n','\tlet progress = $state<Progress | null>(null);\n','\tlet syncing = $state(false);\n','\tlet sync: AbortController | null = null;\n','\t\tsync?.abort();\n\t\tsync = null;\n\t\tsyncing = false;\n']:
        s = swap(s,item,'')
    s = swap(s, 'replyToAlbum, syncAll, type Card, type Progress', 'replyToAlbum, type Card')
    s = swap(s, 'albumKey, hasAlbumDisk, saveAlbum, verifyShare', 'albumKey, hasAlbumDisk, verifyShare')
    a, b = s.index('\tasync function runSync()'), s.index('\tasync function reply(')
    s = s[:a] + s[b:]
    a = s.index('\t\t\tif (hasAlbumDisk()) void saveAlbum(')
    b = s.index('\t\t\tawait openAlbumLightbox(', a)
    s = s[:a] + s[b:]
    s = swap(s,'albumId: card.albumId, cacheOwner: card.owner, slides: checked.slides,','albumId: card.albumId, saveRef: hasAlbumDisk() ? card : undefined, slides: checked.slides,\n\t\t\t\tonSaved: () => { if (valid()) void refresh(); },')
    # openVerified can return tagged URLs for the sync pipeline. The viewer only gets untagged ones.
    s = swap(s,'slides: checked.slides,','slides: checked.slides.map((slide) => ({ ...slide, url: slide.url.replace(/\\?album=[0-9.]+$/, "") })),')
    a = s.index('\t\t\t{#if !covered && hasAlbumDisk()}')
    b = s.index('\t\t</header>',a)
    s = s[:a] + s[b:]
    a = s.index('\t\t\t{#if hasAlbumDisk()}')
    b = s.index('\t\t\t{#if notice}',a)
    s = s[:a] + '\t\t\t{#if hasAlbumDisk()}<p class="text-xs text-muted-foreground">Open an album and tap Save. Nothing is downloaded to this list automatically. Internet is required to verify access.</p>{/if}\n' + s[b:]
    s = swap(s,'{#if loading || (syncing && !shown.length && !shownLinks.length)}','{#if loading}')
    return swap(s,'Open an ordinary album in a chat or sync your albums. Timed and view-once shares stay in the original chat.','Open an album in its chat and tap Save. Timed and view-once shares cannot be saved.')

def gallery_test(s):
    s = swap(s, 'expect(screen.getByRole("button", { name: "Sync all albums" })).toBeTruthy();','expect(screen.queryByRole("button", { name: "Sync all albums" })).toBeNull();')
    s = swap(s, 'albumId: 8, cacheOwner: 7, onreply: expect.any(Function),','albumId: 8, saveRef: expect.objectContaining({ owner: 7 }), onreply: expect.any(Function),\n\t\tslides: [{ url: "ogmedia://localhost/iXYZ", contentId: 1 }],')
    return swap(s,'await vi.waitFor(() => expect(mocks.invoke).toHaveBeenCalledWith("cache_album_block", expect.objectContaining({ offset: 0 })));','expect(mocks.invoke).not.toHaveBeenCalledWith("cache_album_block", expect.anything());')

modify("src/lib/chat/album-sync.ts", sync)
modify("src/routes/(protected)/chat/[conversationId]/messages/message/AlbumMessage.svelte", msg)
modify("src/lib/components/album/AlbumPreview.svelte", preview)
modify("src/lib/components/album/album-lightbox.ts", lightbox)
modify("src/routes/(protected)/received-albums/+page.svelte", gallery)
modify("src/lib/components/album/album-gallery.svelte.test.ts", gallery_test)
for p,s in edits.items():
    p.write_text(s,encoding="utf-8",newline="\n")
print(f"Applied manual album saving: {len(edits)} files")
