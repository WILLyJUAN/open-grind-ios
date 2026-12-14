<script lang="ts">
	import { onMount } from "svelte";
	import CaretLeftIcon from "phosphor-svelte/lib/CaretLeftIcon";
	import VideoIcon from "phosphor-svelte/lib/VideoIcon";
	import DownloadSimpleIcon from "phosphor-svelte/lib/DownloadSimpleIcon";
	import MagnifyingGlassIcon from "phosphor-svelte/lib/MagnifyingGlassIcon";

	import {
		accountEpoch,
		isAccountEpochCurrent,
	} from "#lib/api/account-caches.ts";
	import { openedAlbums } from "#lib/chat/opened-albums.ts";
	import { lastAlbumAttempt } from "#lib/chat/album-cache.ts";
	import { listSaved, type LocalAlbum } from "#lib/chat/offline-albums.ts";
	import { matureContentCovered } from "#lib/components/mature-content/mature-content.ts";
	import { screenRoot } from "#lib/components/navigation/stack/screen-root.ts";
	import PageTitle from "#lib/components/shared/PageTitle.svelte";
	import { goBack } from "#lib/util/history.ts";
	import { openLightbox } from "#lib/util/photoswipe/index.ts";
	import ChatAlbums from "#lib/components/album/ChatAlbums.svelte";
	import type { PageData } from "./$types";

	let { data }: { data: PageData } = $props();
	let saved = $state<LocalAlbum[]>([]);
	let tab = $state<"saved" | "chats">("saved");
	let query = $state("");
	let loading = $state(true);
	let failed = $state(false);
	let notice = $state("");
	let result = $state("");
	let request = 0;
	const epoch = accountEpoch();
	let disposed = false;
	let viewer: AbortController | null = null;
	const active = () => !disposed && isAccountEpochCurrent(epoch);
	const shown = $derived(
		saved.filter((album) =>
			album.title.toLowerCase().includes(query.trim().toLowerCase()),
		),
	);
	const covered = $derived(matureContentCovered());

	async function reload() {
		const current = ++request;
		loading = true;
		failed = false;
		try {
			const attempt = await lastAlbumAttempt();
			if (!active() || current !== request) return;
			const history = openedAlbums();
			const albums = await listSaved(data.ourProfileId, history);
			if (active() && current === request) {
				saved = albums;
				const recent = history[0];
				const lastSaved =
					!!recent?.openedAt &&
					!!recent.cacheOwner &&
					albums.some((a) => a.id === recent.cacheOwner + "/" + recent.albumId);
				result = lastSaved
					? "Available on device"
					: attempt?.album === recent?.albumId
						? (attempt?.status ?? "")
						: "";
			}
		} catch {
			if (active() && current === request) failed = true;
		} finally {
			if (active() && current === request) loading = false;
		}
	}

	onMount(() => {
		void reload();
		const refresh = () => {
			if (active() && !document.hidden) void reload();
		};
		window.addEventListener("pageshow", refresh);
		document.addEventListener("visibilitychange", refresh);
		return () => {
			window.removeEventListener("pageshow", refresh);
			document.removeEventListener("visibilitychange", refresh);
			disposed = true;
			viewer?.abort();
		};
	});

	async function open(album: LocalAlbum) {
		if (!active() || viewer || covered) return;
		const controller = new AbortController();
		viewer = controller;
		notice = "";
		try {
			await openLightbox({
				items: album.items.map(({ src }) => ({ src })),
				videoAt: (index) => {
					const file = album.items[index];
					return file?.video ? { src: file.src, poster: null } : null;
				},
				signal: controller.signal,
				onClosed: () => {
					viewer = null;
				},
				configure: (lightbox) =>
					lightbox.on("loadError", () => {
						if (active())
							notice =
								"A local file is missing or damaged. Open the original chat to save it again.";
					}),
			});
		} catch {
			viewer = null;
			if (active()) notice = "Could not open the saved media.";
		}
	}
</script>

<PageTitle page="Albums" />
<main
	{@attach screenRoot}
	class="min-h-dvh bg-background pt-(--safe-area-top) px-safe pb-(--safe-area-bottom)"
>
	<div class="mx-auto flex w-full max-w-3xl flex-col gap-4 px-4 py-3">
		<header class="flex items-center gap-2">
			<button
				type="button"
				aria-label="Back"
				class="-ms-2 grid size-11 place-items-center rounded-full"
				onclick={() => goBack({ fallback: "/" })}
				><CaretLeftIcon size={23} weight="bold" /></button
			>
			<h1 class="text-2xl font-bold tracking-tight">Albums</h1>
		</header>
		<div
			role="group"
			aria-label="Album source"
			class="grid grid-cols-2 gap-1 rounded-xl bg-secondary p-1"
		>
			<button
				type="button"
				aria-pressed={tab === "saved"}
				class="min-h-10 rounded-lg text-sm font-semibold aria-pressed:bg-background aria-pressed:shadow-sm"
				onclick={() => {
					if (tab !== "saved") {
						tab = "saved";
						query = "";
						void reload();
					}
				}}>On device</button
			>
			<button
				type="button"
				aria-pressed={tab === "chats"}
				class="min-h-10 rounded-lg text-sm font-semibold aria-pressed:bg-background aria-pressed:shadow-sm"
				onclick={() => {
					tab = "chats";
					query = "";
					void reload();
				}}>From chats</button
			>
		</div>
		<label
			class="flex items-center gap-2 rounded-xl bg-secondary/60 px-3 text-muted-foreground"
		>
			<MagnifyingGlassIcon size={19} />
			<input
				type="search"
				class="min-h-11 w-full bg-transparent text-base text-foreground"
				aria-label="Search by sender"
				placeholder="Search by sender"
				bind:value={query}
			/>
		</label>
		{#if tab === "chats"}
			<ChatAlbums {query} {result} />
		{:else if covered}
			<p class="py-10 text-center text-sm text-muted-foreground">
				Media is hidden by your visibility settings.
			</p>
		{:else if loading}
			<p role="status" class="py-10 text-center text-sm text-muted-foreground">
				Reading saved albums…
			</p>
		{:else if failed}
			<p role="status">Could not read storage on this device.</p>
			<button
				type="button"
				class="min-h-11 rounded-xl bg-secondary"
				onclick={() => void reload()}>Try again</button
			>
		{:else if !shown.length}
			<div
				class="mx-auto flex max-w-xs flex-col items-center gap-3 py-12 text-center"
			>
				<DownloadSimpleIcon size={34} />
				<h2 class="font-semibold">
					{query ? "No matching albums" : "No saved albums yet"}
				</h2>
				<p class="text-sm text-muted-foreground">
					{query
						? "Try another sender name."
						: result ||
							"Open an eligible album in a chat. Viewed photos and fully loaded videos will appear here."}
				</p>
				{#if !query}
					<button
						type="button"
						class="min-h-11 rounded-full bg-secondary px-4 text-sm font-semibold"
						onclick={() => void reload()}>Refresh saved albums</button
					>
				{/if}
			</div>
		{:else}
			<p class="flex items-center gap-2 text-sm text-muted-foreground">
				<DownloadSimpleIcon size={16} />Available offline · Up to 500 MB
			</p>
			{#if notice}<p role="status" class="text-sm">{notice}</p>{/if}
			<div class="grid grid-cols-2 gap-x-3 gap-y-5 sm:grid-cols-3">
				{#each shown as album (album.id)}
					{@const cover = album.items.find((file) => !file.video)}
					{@const videos = album.items.filter((file) => file.video).length}
					<button
						type="button"
						class="min-w-0 text-start"
						onclick={() => void open(album)}
					>
						<div
							class="relative mb-2 grid aspect-square place-items-center overflow-hidden rounded-2xl bg-secondary"
						>
							{#if cover}
								<img
									src={cover.src}
									loading="lazy"
									alt=""
									class="absolute inset-0 size-full object-cover"
								/>
							{:else}
								<VideoIcon size={36} />
							{/if}
							{#if videos}
								<span
									class="absolute end-2 bottom-2 flex items-center gap-1 rounded-full bg-black/75 px-2 py-1 text-xs font-semibold text-white"
									><VideoIcon size={15} weight="fill" />{videos}</span
								>
							{/if}
						</div>
						<p class="truncate text-sm font-semibold">{album.title}</p>
						<p class="text-xs text-muted-foreground">
							{album.items.length} saved · {new Date(
								album.saved,
							).toLocaleDateString()}
						</p>
					</button>
				{/each}
			</div>
		{/if}
	</div>
</main>
