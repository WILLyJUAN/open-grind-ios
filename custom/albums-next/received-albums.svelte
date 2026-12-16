<script lang="ts">
	import { onMount } from "svelte";
	import CaretLeftIcon from "phosphor-svelte/lib/CaretLeftIcon";
	import ChatCircleIcon from "phosphor-svelte/lib/ChatCircleIcon";
	import ImagesIcon from "phosphor-svelte/lib/ImagesIcon";
	import DownloadSimpleIcon from "phosphor-svelte/lib/DownloadSimpleIcon";
	import MagnifyingGlassIcon from "phosphor-svelte/lib/MagnifyingGlassIcon";
	import { accountEpoch, isAccountEpochCurrent } from "#lib/api/account-caches.ts";
	import { signedInProfileIdSnapshot } from "#lib/api/current-session.ts";
	import { lastAlbumAttempt, watchAlbumSaves } from "#lib/chat/album-cache.ts";
	import { albumCards, albumChatLinks, openVerified, replyToAlbum, syncAll, type Card, type Progress } from "#lib/chat/album-library.ts";
	import { albumKey, hasAlbumDisk, saveAlbum } from "#lib/chat/album-sync.ts";
	import { listSaved, type LocalAlbum } from "#lib/chat/offline-albums.ts";
	import { openedAlbums } from "#lib/chat/opened-albums.ts";
	import { openAlbumLightbox, type AlbumSlide } from "#lib/components/album/album-lightbox.ts";
	import { matureContentCovered } from "#lib/components/mature-content/mature-content.ts";
	import { screenRoot } from "#lib/components/navigation/stack/screen-root.ts";
	import PageTitle from "#lib/components/shared/PageTitle.svelte";
	import { goBack } from "#lib/util/history.ts";
	import type { PageData } from "./$types";

	let { data }: { data: PageData } = $props();
	let cards = $state<Card[]>([]);
	let chatLinks = $state<ReturnType<typeof albumChatLinks>>([]);
	let saved = $state<LocalAlbum[]>([]);
	let notice = $state("");
	let result = $state("");
	let loading = $state(true);
	let pending = $state("");
	let progress = $state<Progress | null>(null);
	let syncing = $state(false);
	let query = $state("");
	let disposed = false;
	let sequence = 0;
	let session = 0;
	let viewer: AbortController | null = null;
	let sync: AbortController | null = null;
	const epoch = accountEpoch();
	const covered = $derived(matureContentCovered());
	const needle = $derived(query.trim().toLowerCase());
	const shownSaved = $derived(saved.filter((album) => album.title.toLowerCase().includes(needle)));
	const savedIds = $derived(new Set(shownSaved.map((album) => album.id)));
	const shown = $derived(cards.filter((card) => !savedIds.has(albumKey(card)) && card.sender.toLowerCase().includes(needle)));
	const shownLinks = $derived(chatLinks.filter((link) => link.sender.toLowerCase().includes(needle)));
	const active = () => !disposed && !document.hidden && !matureContentCovered()
		&& isAccountEpochCurrent(epoch) && data.ourProfileId === signedInProfileIdSnapshot();

	async function refresh() {
		if (!active()) return;
		const id = ++sequence;
		const history = openedAlbums();
		cards = albumCards(history);
		chatLinks = albumChatLinks(history, cards);
		try {
			const attempt = await lastAlbumAttempt();
			const albums = await listSaved(data.ourProfileId, history);
			if (!active() || id !== sequence) return;
			saved = albums;
			result = attempt?.status ?? "";
		} catch {
			if (active() && id === sequence) result = "Device storage is unavailable. Check free space and try again.";
		} finally {
			if (active() && id === sequence) loading = false;
		}
	}

	function pause() {
		sequence++;
		session++;
		sync?.abort();
		sync = null;
		syncing = false;
		viewer?.abort();
		viewer = null;
		pending = "";
		cards = [];
		chatLinks = [];
		saved = [];
	}
	onMount(() => {
		const unwatch = watchAlbumSaves(() => { if (active()) void refresh(); });
		void refresh();
		const visibility = () => { if (document.hidden) pause(); else void refresh(); };
		document.addEventListener("visibilitychange", visibility);
		return () => {
			unwatch();
			document.removeEventListener("visibilitychange", visibility);
			disposed = true;
			pause();
		};
	});

	async function runSync() {
		if (sync || !active() || !hasAlbumDisk()) return;
		const job = new AbortController();
		sync = job;
		syncing = true;
		progress = null;
		notice = "";
		const valid = () => !job.signal.aborted && active();
		try {
			progress = await syncAll(valid, (value) => {
				if (!valid()) return;
				progress = value;
				const history = openedAlbums();
				cards = albumCards(history);
				chatLinks = albumChatLinks(history, cards);
			});
			if (active() && sync === job) notice = job.signal.aborted ? "Sync stopped." : "Sync finished.";
		} catch {
			if (active() && sync === job) notice = "Sync paused. Check your connection or try again later.";
		} finally {
			if (sync === job) { sync = null; syncing = false; await refresh(); }
		}
	}

	async function reply(card: Card, slide: AlbumSlide, text: string) {
		if (!active()) return;
		notice = "Sending…";
		const sent = await replyToAlbum(card, slide, text, active).catch(() => false);
		if (active()) notice = sent ? "Reply sent." : "Reply not sent. Open the chat to try again.";
	}

async function openSaved(album: LocalAlbum) {
  const rawId = String(album.id ?? "");
  const parts = rawId.split("/");
  const parsedOwner = parts.length > 1 ? Number(parts[0]) : NaN;
  const parsedAlbumId = parts.length > 1 ? Number(parts[1]) : Number(rawId);

  const owner = Number.isFinite(parsedOwner) ? parsedOwner : undefined;
  const albumId = Number.isFinite(parsedAlbumId) ? parsedAlbumId : rawId;

  const card = cards.find((item) => String(item.albumId) === String(albumId));
  if (card) return open(card);
  if (!active() || viewer || !album.items?.length) return;

  const job = new AbortController();
  viewer = job;
  pending = album.id;
  notice = "";

  try {
    await openAlbumLightbox({
      albumId: albumId as number,
      cacheOwner: owner,
      slides: (album.items ?? []).map((item) => ({
        url: item.src,
        contentId: item.item,
        contentType: item.video ? "video/mp4" : "image/jpeg",
        processing: false,
      })) as AlbumSlide[],
      signal: job.signal,
      onClosed: () => {
        if (viewer === job) viewer = null;
      },
    });
  } catch {
    if (active()) notice = "Could not open the saved album.";
    if (viewer === job) viewer = null;
  } finally {
    if (active()) pending = "";
  }
}
	async function open(card: Card) {
		if (!active() || viewer) return;
		const job = new AbortController();
		const key = albumKey(card);
		const pass = session;
		const valid = () => active() && pass === session && !job.signal.aborted;
		viewer = job;
		pending = key;
		notice = "";
		try {
			const checked = await openVerified(card, valid);
			if (!valid()) return;
			const local = saved.find((album) => album.id === key);
			if (!checked) {
				if (local?.items.length) {
					await openAlbumLightbox({
						albumId: card.albumId, cacheOwner: card.owner,
						slides: local.items.map((item) => ({
							url: item.src,
							contentId: item.item,
							contentType: item.video ? "video/mp4" : "image/jpeg",
							processing: false,
						})) as AlbumSlide[],
						signal: job.signal,
						onClosed: () => { if (viewer === job) viewer = null; },
					});
					return;
				}
				notice = "This album is not on the device yet. Open it in the chat while online.";
				viewer = null;
				return;
			}
			if (hasAlbumDisk()) void saveAlbum(card, checked.slides, valid).then((status) => {
				if (!valid()) return;
				if (status.failed) result = "Some files could not be saved. Check your connection or storage.";
				void refresh();
			});
			await openAlbumLightbox({
				albumId: card.albumId, cacheOwner: card.owner, slides: checked.slides,
				signal: job.signal,
				onClosed: () => { if (viewer === job) viewer = null; },
				onreply: ({ slide, text }) => { if (valid()) void reply(card, slide, text); },
			});
		} catch {
			if (valid()) notice = "Could not open this album. Saved copies still open without a connection.";
			if (viewer === job) viewer = null;
		} finally {
			if (valid()) pending = "";
		}
	}

	function chatHref(conversationId: string) {
		return "/chat/" + encodeURIComponent(conversationId);
	}
</script>

<PageTitle page="Albums" />
<main {@attach screenRoot} class="min-h-dvh bg-background pt-(--safe-area-top) px-safe pb-(--safe-area-bottom)">
	<div class="mx-auto flex w-full max-w-3xl flex-col gap-4 px-4 py-3">
		<header class="flex items-center gap-2">
			<button type="button" aria-label="Back" class="-ms-2 grid size-11 place-items-center rounded-full" onclick={() => goBack({ fallback: "/" })}>
				<CaretLeftIcon size={23} weight="bold" />
			</button>
			<h1 class="flex-1 text-2xl font-bold tracking-tight">Albums</h1>
			{#if !covered && hasAlbumDisk()}
				<button type="button" class="flex min-h-11 items-center gap-1.5 rounded-full bg-secondary px-3 text-sm font-semibold"
					onclick={() => { if (syncing) sync?.abort(); else void runSync(); }}>
					{#if !syncing}<DownloadSimpleIcon size={18} />{/if}
					{syncing ? "Stop sync" : "Sync all albums"}
				</button>
			{/if}
		</header>
		{#if covered}
			<p class="py-10 text-center text-sm text-muted-foreground">Media is hidden by your visibility settings.</p>
		{:else}
			<label class="flex items-center gap-2 rounded-xl bg-secondary/60 px-3 text-muted-foreground">
				<MagnifyingGlassIcon size={19} />
				<input type="search" class="min-h-11 w-full bg-transparent text-base text-foreground" aria-label="Search by sender" placeholder="Search by sender" bind:value={query} />
			</label>
			{#if hasAlbumDisk()}
				<p class="text-xs text-muted-foreground">Every album type is saved on this iPhone automatically, up to 500 MB. Older files are deleted to make room. Saved albums open with no connection.</p>
			{/if}
			{#if syncing || progress}
				<p class="text-sm text-muted-foreground" role="status">
					{syncing ? "Syncing… " : ""}{progress?.chats ?? 0} chats · {progress?.albums ?? 0} albums · {progress?.saved ?? 0} files saved
					{#if progress?.skipped} · {progress.skipped} skipped{/if}
					{#if progress?.failed} · {progress.failed} failed{/if}
				</p>
			{/if}
			{#if notice}<p role="status" class="text-sm">{notice}</p>{/if}
			{#if result}<p role="status" class="text-sm text-muted-foreground">{result}</p>{/if}
			{#if loading}
				<p role="status" class="py-10 text-center text-sm text-muted-foreground">Checking albums…</p>
			{:else if !shownSaved.length && !shown.length && !shownLinks.length}
				<div class="mx-auto flex max-w-xs flex-col items-center gap-3 py-12 text-center">
					<ImagesIcon size={36} />
					<h2 class="font-semibold">{query ? "No matching albums" : "No albums yet"}</h2>
					<p class="text-sm text-muted-foreground">{query ? "Try another sender name." : "Open an album in a chat, or sync. Photos and videos are kept on this iPhone."}</p>
				</div>
			{:else}
				{#if shownSaved.length}
					<div class="grid grid-cols-2 gap-x-3 gap-y-5 sm:grid-cols-3">
						{#each shownSaved as album (album.id)}
							{@const owner = Number(album.id.split("/")[0])}
							{@const albumId = Number(album.id.split("/")[1])}
							{@const chat = cards.find((card) => card.owner === owner && card.albumId === albumId)}
							<article class="min-w-0">
								<button type="button" class="block w-full text-start" disabled={!!pending} onclick={() => void openSaved(album)}>
									<div class="relative mb-2 grid aspect-square place-items-center overflow-hidden rounded-2xl bg-secondary">
										{#if album.items[0]}
											<img loading="lazy" decoding="async" src={album.items.find((item) => !item.video)?.src ?? album.items[0].src} alt="" class="absolute inset-0 size-full object-cover" />
										{:else}
											<ImagesIcon size={36} />
										{/if}
									</div>
									<p class="truncate text-sm font-semibold">{album.title}</p>
									<p class="text-xs text-muted-foreground">{pending === album.id ? "Opening…" : album.items.length + " on this iPhone"}</p>
								</button>
								{#if chat}
									<a class="mt-2 flex min-h-11 items-center justify-center gap-2 rounded-full bg-secondary text-sm font-medium"
										href={chatHref(chat.conversationId)} data-sveltekit-preload-data="off"
										aria-label={"Message " + chat.sender}><ChatCircleIcon size={18} />Message</a>
								{/if}
							</article>
						{/each}
					</div>
				{/if}
				{#if shown.length}
					<div class="grid grid-cols-2 gap-x-3 gap-y-5 sm:grid-cols-3">
						{#each shown as card (albumKey(card))}
							{@const key = albumKey(card)}
							<article class="min-w-0">
								<button type="button" class="block w-full text-start" disabled={!!pending} onclick={() => void open(card)}>
									<div class="relative mb-2 grid aspect-square place-items-center overflow-hidden rounded-2xl bg-secondary">
										<ImagesIcon size={36} />
									</div>
									<p class="truncate text-sm font-semibold">{card.sender}</p>
									<p class="text-xs text-muted-foreground">{pending === key ? "Saving…" : "Open album"}</p>
								</button>
								<a class="mt-2 flex min-h-11 items-center justify-center gap-2 rounded-full bg-secondary text-sm font-medium"
									href={chatHref(card.conversationId)} data-sveltekit-preload-data="off"
									aria-label={"Message " + card.sender}><ChatCircleIcon size={18} />Message</a>
							</article>
						{/each}
					</div>
				{/if}
			{/if}
			{#if !loading && shownLinks.length}
				<section aria-label="Albums not saved" class="space-y-2">
					<h2 class="text-sm font-semibold">Albums not saved</h2>
					<p class="text-xs text-muted-foreground">Locked or removed shares stay as a link to the chat.</p>
					{#each shownLinks as link (link.key)}
						<a class="flex min-h-11 items-center gap-2 rounded-xl bg-secondary px-3 text-sm"
							href={chatHref(link.conversationId)}
							data-sveltekit-preload-data="off"
							aria-label={"Open chat with " + link.sender}>
							<ChatCircleIcon size={18} />
							<span class="truncate">{link.sender}</span>
							<span class="ml-auto shrink-0 text-xs text-muted-foreground">Open chat</span>
						</a>
					{/each}
				</section>
			{/if}
		{/if}
	</div>
</main>
