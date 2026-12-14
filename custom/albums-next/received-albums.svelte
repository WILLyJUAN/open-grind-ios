<script lang="ts">
	import { onMount } from "svelte";
	import CaretLeftIcon from "phosphor-svelte/lib/CaretLeftIcon";
	import ChatCircleIcon from "phosphor-svelte/lib/ChatCircleIcon";
	import ImagesIcon from "phosphor-svelte/lib/ImagesIcon";
	import DownloadSimpleIcon from "phosphor-svelte/lib/DownloadSimpleIcon";
	import MagnifyingGlassIcon from "phosphor-svelte/lib/MagnifyingGlassIcon";
	import { accountEpoch, isAccountEpochCurrent } from "#lib/api/account-caches.ts";
	import { signedInProfileIdSnapshot } from "#lib/api/current-session.ts";
	import { lastAlbumAttempt } from "#lib/chat/album-cache.ts";
	import { albumCards, albumChatLinks, openVerified, replyToAlbum, syncAll, type Card, type Progress } from "#lib/chat/album-library.ts";
	import { albumKey, hasAlbumDisk, saveAlbum, verifyShare } from "#lib/chat/album-sync.ts";
	import { listSaved } from "#lib/chat/offline-albums.ts";
	import { openedAlbums } from "#lib/chat/opened-albums.ts";
	import { openAlbumLightbox, type AlbumSlide } from "#lib/components/album/album-lightbox.ts";
	import { matureContentCovered } from "#lib/components/mature-content/mature-content.ts";
	import { screenRoot } from "#lib/components/navigation/stack/screen-root.ts";
	import PageTitle from "#lib/components/shared/PageTitle.svelte";
	import { goBack } from "#lib/util/history.ts";
	import { proxyMediaUrl } from "#lib/util/media.ts";
	import type { PageData } from "./$types";

	let { data }: { data: PageData } = $props();
	let cards = $state<Card[]>([]);
	let chatLinks = $state<ReturnType<typeof albumChatLinks>>([]);
	let counts = $state<Record<string, number>>({});
	let covers = $state<Record<string, string | null>>({});
	let unavailable = $state<Record<string, boolean>>({});
	let query = $state("");
	let notice = $state("");
	let result = $state("");
	let loading = $state(true);
	let revision = $state(0);
	let pending = $state("");
	let progress = $state<Progress | null>(null);
	let syncing = $state(false);
	let disposed = false;
	let sequence = 0;
	let session = 0;
	let viewer: AbortController | null = null;
	let sync: AbortController | null = null;
	const epoch = accountEpoch();
	const covered = $derived(matureContentCovered());
	const shown = $derived(cards.filter((card) => card.sender.toLowerCase().includes(query.trim().toLowerCase())));
	const shownLinks = $derived(chatLinks.filter((link) => link.sender.toLowerCase().includes(query.trim().toLowerCase())));
	const active = () => !disposed && !document.hidden && !matureContentCovered()
		&& isAccountEpochCurrent(epoch) && data.ourProfileId === signedInProfileIdSnapshot();

	async function refresh(renew = false) {
		if (!active()) return;
		const id = ++sequence;
		const history = openedAlbums();
		cards = albumCards(history);
		chatLinks = albumChatLinks(history, cards);
		if (renew) {
			covers = {};
			unavailable = {};
			revision++;
		}
		try {
			const attempt = await lastAlbumAttempt();
			const albums = await listSaved(data.ourProfileId, history);
			if (!active() || id !== sequence) return;
			counts = Object.fromEntries(albums.map((album) => [album.id, album.items.length]));
			const last = history[0];
			result = last?.openedAt && last?.albumId === attempt?.album && !counts[last.owner + "/" + last.albumId]
				? (attempt?.status ?? "") : "";
		} catch {
			if (active() && id === sequence) result = "Device storage is unavailable. Check free space and try again.";
		} finally {
			if (active() && id === sequence) loading = false;
		}
	}

	// Only visible cards can request a cover, and only via their current
	// ordinary share. A stale saved key is never an image source.
	function preview(node: Element, card: Card) {
		const pass = revision;
		const key = albumKey(card);
		let gone = false;
		const valid = () => !gone && active() && revision === pass;
		const load = () => {
			if (!valid() || key in covers || unavailable[key]) return;
			void verifyShare(card, valid).then((share) => {
				if (!valid()) return;
				if (share) covers[key] = proxyMediaUrl(share.body.coverUrl);
				else unavailable[key] = true;
			}).catch(() => { if (valid()) unavailable[key] = true; });
		};
		const observer = typeof IntersectionObserver === "undefined" ? null : new IntersectionObserver((items) => {
			if (items.some((item) => item.isIntersecting)) { observer?.disconnect(); load(); }
		});
		if (observer) observer.observe(node); else load();
		return () => { gone = true; observer?.disconnect(); };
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
		covers = {};
		unavailable = {};
		cards = [];
		chatLinks = [];
	}
	onMount(() => {
		void refresh();
		const visibility = () => { if (document.hidden) pause(); else void refresh(true); };
		document.addEventListener("visibilitychange", visibility);
		return () => {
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
				const discovered = value.seenShares !== progress?.seenShares || value.albums !== progress?.albums;
				progress = value;
				if (discovered) {
					const history = openedAlbums();
					cards = albumCards(history);
					chatLinks = albumChatLinks(history, cards);
				}
			});
			if (active() && sync === job) notice = job.signal.aborted ? "Sync stopped." : "Sync finished.";
		} catch {
			if (active() && sync === job) notice = "Sync paused. Check your connection or try again later.";
		} finally {
			if (sync === job) { sync = null; syncing = false; await refresh(true); }
		}
	}

	async function reply(card: Card, slide: AlbumSlide, text: string) {
		if (!active()) return;
		notice = "Sending…";
		const sent = await replyToAlbum(card, slide, text, active).catch(() => false);
		if (active()) notice = sent ? "Reply sent." : "Reply not sent. Open the chat to try again.";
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
			if (!checked) {
				unavailable[key] = true;
				delete covers[key];
				notice = "No unrestricted files available. Check the original chat.";
				viewer = null;
				return;
			}
			unavailable[key] = false;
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
			if (valid()) {
				delete covers[key];
				unavailable[key] = true;
				notice = "Unable to verify this album. Check your connection or open the chat.";
			}
			if (viewer === job) viewer = null;
		} finally {
			if (valid()) pending = "";
		}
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
				<p class="text-xs text-muted-foreground">Sync checks all chats and saves unrestricted photos and videos in this app, up to 500 MB. Internet is required to verify access.</p>
			{/if}
			{#if syncing || progress}
				<p class="text-sm text-muted-foreground" role="status">
					{syncing ? "Syncing… " : ""}{progress?.chats ?? 0} chats · {progress?.albums ?? 0} albums · {progress?.saved ?? 0} files saved
					{#if progress?.seenShares} · {progress.seenShares} share messages{/if}
					{#if progress?.unknownShares} · {progress.unknownShares} unrecognized{/if}
					{#if progress?.skipped} · {progress.skipped} skipped{/if}
					{#if progress?.failed} · {progress.failed} failed{/if}
				</p>
				{#if progress?.issues}
					<p class="text-xs text-muted-foreground" aria-label="Sync details">
						{#if progress.issues.history} · {progress.issues.history} chat history errors{/if}
						{#if progress.issues.singleView} · {progress.issues.singleView} view-once{/if}
						{#if progress.issues.timed} · {progress.issues.timed} have a time limit{/if}
						{#if progress.issues.unknownDuration} · {progress.issues.unknownDuration} duration could not be verified{/if}
						{#if progress.issues.locked} · {progress.issues.locked} locked or revoked{/if}
						{#if progress.issues.owner} · {progress.issues.owner} sender could not be verified{/if}
						{#if progress.issues.verify} · {progress.issues.verify} could not confirm share access{/if}
						{#if progress.issues.media} · {progress.issues.media} no eligible media or album load error{/if}
						{#if progress.issues.write} · {progress.issues.write} download or storage failures{/if}
					</p>
				{/if}
			{/if}
			{#if notice}<p role="status" class="text-sm">{notice}</p>{/if}
			{#if result}<p role="status" class="text-sm text-muted-foreground">{result}</p>{/if}
			{#if loading || (syncing && !shown.length && !shownLinks.length)}
				<p role="status" class="py-10 text-center text-sm text-muted-foreground">Checking albums…</p>
			{:else if !shown.length && !shownLinks.length}
				<div class="mx-auto flex max-w-xs flex-col items-center gap-3 py-12 text-center">
					<ImagesIcon size={36} />
					<h2 class="font-semibold">{query ? "No matching albums" : "No accessible albums yet"}</h2>
					<p class="text-sm text-muted-foreground">{query ? "Try another sender name." : "Open an ordinary album in a chat or sync your albums. Timed and view-once shares stay in the original chat."}</p>
				</div>
			{:else if shown.length}
				{#key revision}
					<div class="grid grid-cols-2 gap-x-3 gap-y-5 sm:grid-cols-3">
						{#each shown as card (albumKey(card))}
							{@const key = albumKey(card)}
							<article class="min-w-0" {@attach (node) => preview(node, card)}>
								<button type="button" class="block w-full text-start" disabled={!!pending} onclick={() => void open(card)}>
									<div class="relative mb-2 grid aspect-square place-items-center overflow-hidden rounded-2xl bg-secondary">
										{#if covers[key] && !unavailable[key]}
											<img src={covers[key] ?? undefined} alt="" class="absolute inset-0 size-full object-cover" onerror={() => { covers[key] = null; }} />
										{:else}
											<ImagesIcon size={36} />
										{/if}
									</div>
									<p class="truncate text-sm font-semibold">{card.sender}</p>
									<p class="text-xs text-muted-foreground">
										{pending === key ? "Checking…" : unavailable[key] ? "Check access" : counts[key] ? counts[key] + " saved" : "Open album"}
									</p>
								</button>
								<a class="mt-2 flex min-h-11 items-center justify-center gap-2 rounded-full bg-secondary text-sm font-medium"
									href={"/chat/" + encodeURIComponent(card.conversationId)} data-sveltekit-preload-data="off"
									aria-label={"Message " + card.sender}><ChatCircleIcon size={18} />Message</a>
							</article>
						{/each}
					</div>
				{/key}
			{/if}
			{#if !loading && shownLinks.length}
				<section aria-label="Albums not saved" class="space-y-2">
					<h2 class="text-sm font-semibold">Albums not saved</h2>
					<p class="text-xs text-muted-foreground">These are chat links, not saved photos or videos.</p>
					{#each shownLinks as link (link.key)}
						<a class="flex min-h-11 items-center gap-2 rounded-xl bg-secondary px-3 text-sm"
							href={"/chat/" + encodeURIComponent(link.conversationId)}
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
