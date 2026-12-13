<script lang="ts">
	import { onDestroy } from "svelte";
	import {
		accountEpoch,
		isAccountEpochCurrent,
	} from "#lib/api/account-caches.ts";
	import {
		clearOpenedAlbums,
		openedAlbums,
		rememberOpenedAlbum,
		type OpenedAlbum,
	} from "#lib/chat/opened-albums.ts";
	import { persistentOwner } from "#lib/chat/album-cache.ts";
	import { getConversations } from "#lib/api/messaging/conversations.ts";
	import { getConversationMessages } from "#lib/api/messaging/messages.ts";
	import {
		forgetAlbumSlides,
		loadAlbumSlides,
		openAlbumLightbox,
	} from "#lib/components/album/album-lightbox.ts";
	import { matureContentCovered } from "#lib/components/mature-content/mature-content.ts";
	import PageTitle from "#lib/components/shared/PageTitle.svelte";
	import type { ApiResponseMessage } from "#lib/model/messaging/messages.ts";
	import type { PageData } from "./$types";

	let { data }: { data: PageData } = $props();
	type AlbumMessage = Extract<
		ApiResponseMessage,
		{ type: "Album" | "ExpiringAlbum" | "ExpiringAlbumV2" }
	>;
	type Entry = OpenedAlbum;
	type Chat = { id: string; name: string; cursor?: string; done: boolean };
	let entries = $state<Entry[]>(openedAlbums());
	let chats = $state<Chat[]>([]);
	let inboxPage = $state<number | null>(1);
	let busy = $state(false);
	let notice = $state("");
	let selected = $state("");
	let query = $state("");
	let availableOnly = $state(false);
	const epoch = accountEpoch();
	let destroyed = false;
	let viewer: AbortController | null = null;
	const active = () => !destroyed && isAccountEpochCurrent(epoch);
	onDestroy(() => {
		destroyed = true;
		viewer?.abort();
	});

	function isAlbum(m: ApiResponseMessage): m is AlbumMessage {
		return (
			m.type === "Album" ||
			m.type === "ExpiringAlbum" ||
			m.type === "ExpiringAlbumV2"
		);
	}
	function isAvailable(m: AlbumMessage): boolean {
		const now = Date.now();
		return (
			!m.unsent &&
			m.body.isViewable &&
			(m.body.expiresAt === null || m.body.expiresAt > now) &&
			(m.body.viewableUntil == null || m.body.viewableUntil > now)
		);
	}
	function add(m: ApiResponseMessage, sender: string) {
		if (
			!isAlbum(m) ||
			m.unsent ||
			m.senderId === data.ourProfileId ||
			m.body.ownerProfileId === data.ourProfileId
		)
			return;
		const entry: Entry = {
			albumId: m.body.albumId,
			conversationId: m.conversationId,
			cacheOwner: persistentOwner(m),
			messageId: m.messageId,
			sender,
			timestamp: m.timestamp,
			status: isAvailable(m) ? "available" : "unavailable",
		};
		const index = entries.findIndex(
			(e) =>
				e.albumId === entry.albumId &&
				e.conversationId === entry.conversationId,
		);
		if (index !== -1 && entries[index]!.timestamp > entry.timestamp) return;
		entries = index === -1 ? [...entries, entry] : entries.with(index, entry);
		rememberOpenedAlbum(entry);
	}
	async function scanChat(chat: Chat) {
		if (chat.done) return;
		const result = await getConversationMessages({
			conversationId: chat.id,
			...(chat.cursor === undefined ? {} : { pageKey: chat.cursor }),
		});
		if (!active()) return;
		for (const m of result.messages) add(m, result.profile.name || chat.name);
		const cursor = result.messages.at(-1)?.messageId;
		const index = chats.findIndex((c) => c.id === chat.id);
		if (index !== -1)
			chats = chats.with(index, {
				...chat,
				cursor: cursor ?? chat.cursor,
				done: cursor === undefined || cursor === chat.cursor,
			});
	}
	async function scanNext() {
		if (busy) return;
		busy = true;
		notice = "";
		try {
			let batch = chats
				.filter((c) => c.cursor === undefined && !c.done)
				.slice(0, 5);
			if (batch.length === 0 && inboxPage !== null) {
				const page = inboxPage;
				const response = await getConversations({ page });
				if (!active()) return;
				const seen = new Set(chats.map((c) => c.id));
				chats = [
					...chats,
					...response.entries
						.filter((c) => !seen.has(c.data.conversationId))
						.map((c) => ({
							id: c.data.conversationId,
							name: c.data.name || "Profile",
							done: false,
						})),
				];
				inboxPage =
					response.nextPage === page || !response.nextPage
						? null
						: response.nextPage;
				batch = chats
					.filter((c) => c.cursor === undefined && !c.done)
					.slice(0, 5);
			}
			let failed = 0;
			for (const chat of batch) {
				try {
					await scanChat(chat);
				} catch {
					failed++;
				}
				if (!active()) return;
			}
			notice = failed
				? "Some chats could not be checked. Try again or select a chat."
				: "Checked " + batch.length + " chats.";
		} catch {
			if (active()) notice = "Could not load chats. Try again.";
		} finally {
			if (active()) busy = false;
		}
	}
	async function older() {
		const chat = chats.find((c) => c.id === selected);
		if (!chat || chat.done || busy) return;
		busy = true;
		notice = "";
		try {
			await scanChat(chat);
			if (active()) notice = "Checked another message page.";
		} catch {
			if (active()) notice = "Could not load older messages.";
		} finally {
			if (active()) busy = false;
		}
	}
	function mark(entry: Entry, status: Entry["status"]) {
		entries = entries.map((e) =>
			e.albumId === entry.albumId && e.conversationId === entry.conversationId
				? { ...e, status }
				: e,
		);
	}
	async function open(entry: Entry) {
		if (busy || viewer || !active()) return;
		if (matureContentCovered()) {
			notice = "Media is hidden by your content visibility settings.";
			return;
		}
		busy = true;
		notice = "";
		try {
			forgetAlbumSlides(entry.albumId);
			const slides = await loadAlbumSlides(entry.albumId, entry.cacheOwner);
			if (!active()) return;
			if (slides.length === 0) {
				mark(entry, "unavailable");
				notice = "No available album items.";
				return;
			}
			mark(entry, "available");
			if (!rememberOpenedAlbum(entry))
				notice = "History could not be saved to device storage.";
			const controller = new AbortController();
			viewer = controller;
			await openAlbumLightbox({
				albumId: entry.albumId,
				slides,
				signal: controller.signal,
				onClosed: () => {
					viewer = null;
					forgetAlbumSlides(entry.albumId);
				},
			});
		} catch {
			viewer = null;
			if (active()) {
				mark(entry, "unknown");
				notice = "Could not open this album.";
			}
		} finally {
			if (active()) busy = false;
		}
	}
	const shown = $derived(
		entries
			.filter(
				(e) =>
					(!availableOnly || e.status === "available") &&
					e.sender.toLowerCase().includes(query.trim().toLowerCase()),
			)
			.toSorted((a, b) => b.timestamp - a.timestamp),
	);
	const moreChats = $derived(
		inboxPage !== null || chats.some((c) => c.cursor === undefined && !c.done),
	);
</script>

<PageTitle page="Received albums" />
<main
	class="mx-auto flex w-full max-w-3xl flex-col gap-4 px-4 pt-3 pb-nav-clear"
>
	<div class="flex items-center justify-between gap-2">
		<h1 class="text-xl font-semibold">Received albums</h1>
		<a href="/chat" class="rounded-full bg-secondary px-4 py-2 text-sm">Inbox</a
		>
	</div>
	<p class="text-sm text-muted-foreground">
		Find album shares in your existing chats. On iOS, viewed media from eligible
		albums is encrypted on this device (up to 500 MB).
	</p>
	<div class="flex flex-wrap items-center gap-2">
		<button
			type="button"
			class="rounded-full bg-primary px-4 py-2 text-primary-foreground disabled:opacity-50"
			disabled={busy || !moreChats}
			onclick={() => void scanNext()}
			>{busy ? "Checking…" : "Scan next 5 chats"}</button
		>
		<input
			aria-label="Search by sender"
			placeholder="Search by sender"
			class="min-w-0 flex-1 rounded-full bg-secondary px-4 py-2"
			bind:value={query}
		/>
	</div>
	<label class="flex items-center gap-2 text-sm"
		><input type="checkbox" bind:checked={availableOnly} /> Available in chat</label
	>
	{#if chats.length}
		<div class="flex flex-wrap items-center gap-2">
			<select
				aria-label="Chat for older messages"
				class="min-w-0 flex-1 rounded-full bg-secondary px-3 py-2 text-sm"
				bind:value={selected}
			>
				<option value="">Choose chat for older messages</option>
				{#each chats as chat (chat.id)}<option value={chat.id}
						>{chat.name}{chat.done ? " (end)" : ""}</option
					>{/each}
			</select>
			<button
				type="button"
				disabled={busy ||
					!selected ||
					chats.find((c) => c.id === selected)?.done}
				class="rounded-full bg-secondary px-3 py-2 text-sm disabled:opacity-50"
				onclick={() => void older()}>Older messages</button
			>
		</div>
	{/if}
	<div class="flex justify-end">
		<button
			type="button"
			class="text-xs text-muted-foreground underline"
			disabled={busy}
			onclick={() => {
				if (!clearOpenedAlbums()) {
					notice = "Could not clear stored history.";
					return;
				}
				entries = [];
				chats = [];
				inboxPage = 1;
				selected = "";
				notice = "Album history cleared.";
			}}>Clear history</button
		>
	</div>
	<p role="status" class="text-sm text-muted-foreground">
		{notice || entries.length + " album shares found"}
	</p>
	{#if shown.length === 0}
		<p class="py-8 text-center text-muted-foreground">
			No matching album shares yet.
		</p>
	{:else}
		{#each shown as entry (entry.conversationId + ":" + entry.albumId)}
			<div class="flex flex-col gap-2 rounded-xl bg-secondary/50 p-3">
				<div class="flex items-center justify-between gap-2">
					<span class="min-w-0 truncate font-semibold">{entry.sender}</span>
					<span class="text-xs text-muted-foreground"
						>{new Date(entry.timestamp).toLocaleDateString()}</span
					>
				</div>
				<p class="text-xs text-muted-foreground">
					{entry.status === "available"
						? "Available in chat"
						: entry.status === "unavailable"
							? "Unavailable in chat"
							: "Saved in history"}
				</p>
				<div class="flex gap-2">
					<button
						type="button"
						disabled={busy}
						class="flex-1 rounded-full bg-primary px-3 py-2 text-sm text-primary-foreground disabled:opacity-50"
						onclick={() => void open(entry)}>Open</button
					>
					<a
						class="flex-1 rounded-full bg-secondary px-3 py-2 text-center text-sm"
						href={"/chat/" + encodeURIComponent(entry.conversationId)}
						>Open chat</a
					>
				</div>
			</div>
		{/each}
	{/if}
</main>
