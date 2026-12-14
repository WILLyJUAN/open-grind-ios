"""Open Grind album overlay, after custom/album. Fail rather than clobber local edits."""
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = Path(sys.argv[1]).resolve()
files = {}

def read(p):
    return p.read_text(encoding="utf-8")

def copy(source, target, old=None):
    p = ROOT / target
    code = read(HERE / source)
    if p.exists() and read(p) != code and (old is None or read(p) != read(HERE.parent / 'album' / old)):
        raise RuntimeError(f'Unexpected album module: {target}')
    files[p] = code

def patch(path, *edits):
    p = ROOT / path
    text = read(p)
    for old, new in edits:
        if text.count(new) == 1:
            continue
        if text.count(old) != 1:
            raise RuntimeError(f'{path}: expected exactly one match for {old[:85]!r}')
        text = text.replace(old, new, 1)
    files[p] = text

copy("received-albums.svelte", "src/routes/(protected)/received-albums/+page.svelte", "received-albums.svelte")
for name in ("album-sync.ts", "album-library.ts"):
    copy(name, "src/lib/chat/" + name)
for name in ("album-library.test.ts", "album-gallery.svelte.test.ts"):
    if (HERE / name).exists():
        copy(name, "src/lib/components/album/" + name)

patch("src/lib/components/album/album.ts",
      ('return mediaFileKindOf(contentType) === "video";',
       'return /^(video|mp4|mov)$/i.test(contentType) || mediaFileKindOf(contentType.toLowerCase()) === "video";'))
patch("src/lib/chat/album-cache.ts",
      ('(?:photo|image|jpe?g|png|webp)$', '(?:photo|image|jpe?g|png|webp|video|mp4|mov)$'),
      ('export function persistentOwner(', 'export function albumCandidateOwner('),
      ('\t\towner <= 0 ||\n\t\t!body.isViewable ||', '\t\towner <= 0 || // Fresh viewability is verified separately.'),
      ('export function albumMediaUrl(', """// History is just a candidate. The current verified grant must still be viewable.
export function persistentOwner(message?: ApiResponseMessage): number | undefined {
	if (message?.type !== "Album" || !message.body.isViewable) return;
	return albumCandidateOwner(message);
}

export function albumMediaUrl("""))
patch("src/lib/components/album/album-lightbox.ts",
      ('const album = await getAlbumContent(albumId);', '''const album = await getAlbumContent(albumId);
	if (cacheOwner !== undefined && (
		!isAccountEpochCurrent(epoch) || forgetCountOf(albumId) !== forgetCount
		|| !album.albumViewable || album.albumId !== albumId || album.profileId !== cacheOwner
	)) return [];'''),
      ('if (cacheOwner === undefined && !forgottenMeanwhile', '''if (cacheOwner !== undefined && forgottenMeanwhile) return [];
	if (cacheOwner === undefined && !forgottenMeanwhile'''))
patch("src/routes/(protected)/chat/[conversationId]/messages/message/AlbumMessage.svelte",
      ('import { persistentOwner }', '''import { reference } from "#lib/chat/album-sync.ts";
	import { persistentOwner }'''),
      ('cacheOwner={persistentOwner(original)}', '''cacheOwner={persistentOwner(original)}
		cacheShare={reference(original)}'''))
patch("src/lib/components/album/AlbumPreview.svelte",
      ('import { showErrorToast }', '''import { accountEpoch, isAccountEpochCurrent } from "#lib/api/account-caches.ts";
	import { hasAlbumDisk, saveAlbum, verifyShare, type ShareRef } from "#lib/chat/album-sync.ts";
	import { showErrorToast }'''),
      ('\t\tcacheOwner,\n\t\tonAlbumOpen,', '\t\tcacheOwner,\n\t\tcacheShare,\n\t\tonAlbumOpen,'),
      ('cacheOwner?: number;', 'cacheOwner?: number;\n\t\tcacheShare?: ShareRef;'),
      ('''const loading = cacheOwner === undefined
			? loadAlbumSlides(albumId)
			: loadAlbumSlides(albumId, cacheOwner);''', '''const source = cacheShare;
		const epoch = accountEpoch();
		const active = () => isAccountEpochCurrent(epoch) && !document.hidden && !matureContentCovered();
		const loading = source && hasAlbumDisk()
			? verifyShare(source, () => active() && !controller.signal.aborted).then((message) => {
					if (!message || !active() || controller.signal.aborted) throw new Error("Album access could not be verified");
					return loadAlbumSlides(source.albumId, source.owner);
				})
			: cacheOwner === undefined ? loadAlbumSlides(albumId) : loadAlbumSlides(albumId, cacheOwner);'''),
      ('\t\t\t\tpreview =\n\t\t\t\t\tslides.length', '''				if (source && hasAlbumDisk() && active()) void saveAlbum(source, slides, active);
				preview =
					slides.length'''))
patch("src-tauri/src/media/stream/album.rs",
      ('// None hands unsupported CDN replies', read(HERE / "prefetch.rs").rstrip() + '\n\n// None hands unsupported CDN replies'),
      ('pub(crate) async fn local<R: Runtime>(', '#[cfg(test)]\npub(crate) async fn local<R: Runtime>('))
patch("src-tauri/src/media/mod.rs",
      ('#[tauri::command]\npub async fn media_failure(', '''#[cfg(target_os = "ios")]
#[tauri::command]
pub async fn cache_album_block(app: AppHandle, src: String, offset: u64) -> Result<u64, &'static str> {
	if cfg!(demo) || !src.starts_with("ogmedia://localhost/") {
		return Err("tag");
	}
	let target = decode_target(target_path_of(&src).ok_or("tag")?).ok_or("tag")?;
	let (_, query) = src.split_once('?').ok_or("tag")?;
	album::cache_block(&app, &target, query, offset).await
}

#[tauri::command]
pub async fn media_failure('''),
      ('''let local = if let Some(key) = request.uri().path().strip_prefix("/saved-") {
			Some(album::local(app, key, range.as_deref(), is_head).await)''',
       '''let local = if request.uri().path().starts_with("/saved-") {
			// A stale catalog key must never grant access after a share is revoked.
			Some(refused(StatusCode::NOT_FOUND))'''))
patch("src-tauri/src/lib.rs",
      ('            media::confirm_album_photo,', '''            media::confirm_album_photo,
            #[cfg(target_os = "ios")]
            media::cache_album_block,'''))

cache = files[ROOT / "src/lib/chat/album-cache.ts"]
candidate = cache.split("export function albumCandidateOwner(", 1)[1].split("export function persistentOwner(", 1)[0]
verified = cache.split("export function persistentOwner(", 1)[1].split("export function albumMediaUrl(", 1)[0]
if "body.isViewable" in candidate or "!message.body.isViewable" not in verified:
    raise RuntimeError("Incorrect generated album access split")

for p, code in files.items():
    if not p.exists() or read(p) != code:
        p.write_text(code, encoding="utf-8", newline="\n")
if '--stage' in sys.argv:
    subprocess.run(['git', '-C', str(ROOT), 'add', '--', *[str(p.relative_to(ROOT)) for p in files]], check=True)
print(f'Applied verified album gallery: {len(files)} files.')
