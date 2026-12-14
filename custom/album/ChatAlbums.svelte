<script lang="ts">
	import { onDestroy } from "svelte";
	import {
		accountEpoch,
		isAccountEpochCurrent,
	} from "#lib/api/account-caches.ts";
	import { getConversations } from "#lib/api/messaging/conversations.ts";
	import { getConversationMessages } from "#lib/api/messaging/messages.ts";
	import {
		rememberShares,
		openedAlbums,
		clearOpenedAlbums,
	} from "#lib/chat/opened-albums.ts";
	let { query, result }: { query: string; result: string } = $props();
	type Chat = { id: string; name: string; cursor?: string; done: boolean };
	let entries = $state(openedAlbums());
	let chats = $state<Chat[]>([]);
	let inboxPage = $state<number | null>(1);
	let selected = $state("");
	let busy = $state(false);
	let notice = $state("");
	const epoch = accountEpoch();
	let destroyed = false;
	const active = () => !destroyed && isAccountEpochCurrent(epoch);
	onDestroy(() => {
		destroyed = true;
	});
	const more = $derived(
		inboxPage !== null || chats.some((c) => !c.done && c.cursor === undefined),
	);
	const shown = $derived(
		entries.filter((e) =>
			e.sender.toLowerCase().includes(query.trim().toLowerCase()),
		),
	);
	async function scanChat(chat: Chat) {
		if (chat.done) return;
		const result = await getConversationMessages({
			conversationId: chat.id,
			...(chat.cursor === undefined ? {} : { pageKey: chat.cursor }),
		});
		if (!active()) return;
		rememberShares(result.messages, result.profile.name || chat.name);
		entries = openedAlbums();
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
</script>

<p class="text-sm text-muted-foreground">
	Includes timed and view-once shares. Open the original chat to view them
	online.
</p>
<div class="flex flex-wrap items-center gap-3">
	<button
		type="button"
		class="min-h-11 rounded-full bg-secondary px-4 text-sm font-semibold disabled:opacity-50"
		disabled={busy || !more}
		onclick={() => void scanNext()}
		>{busy ? "Scanning…" : "Scan next 5 chats online"}</button
	>
	<button
		type="button"
		class="text-sm text-muted-foreground underline"
		disabled={busy || !entries.length}
		onclick={() => {
			if (!clearOpenedAlbums()) {
				notice = "Could not clear history.";
				return;
			}
			entries = [];
			chats = [];
			selected = "";
			inboxPage = 1;
			notice = "Chat history cleared. Saved media stays on this device.";
		}}>Clear list</button
	>
</div>
{#if chats.length}
	<div class="flex items-center gap-2">
		<select
			class="min-w-0 flex-1 rounded-xl bg-secondary p-3 text-sm"
			aria-label="Choose chat"
			bind:value={selected}
		>
			<option value="">Select a chat</option>
			{#each chats as chat (chat.id)}<option
					value={chat.id}
					disabled={chat.done}>{chat.name}</option
				>{/each}
		</select>
		<button
			type="button"
			class="min-h-11 text-sm font-medium disabled:opacity-50"
			disabled={busy || !selected || chats.find((c) => c.id === selected)?.done}
			onclick={() => void older()}>Older messages</button
		>
	</div>
{/if}
{#if notice}<p role="status" class="text-sm">{notice}</p>{/if}
<div class="divide-y divide-border">
	{#each shown as entry (entry.conversationId + "/" + entry.messageId)}
		<a
			class="flex items-center gap-3 py-3"
			href={"/chat/" + encodeURIComponent(entry.conversationId)}
			data-sveltekit-preload-data="off"
		>
			<div class="min-w-0 flex-1">
				<div class="truncate font-semibold">{entry.sender}</div>
				{#if entry.openedAt}
					<div class="text-xs text-muted-foreground">
						{entry === entries[0] ? "Last opened" : "Opened"} · {new Date(
							entry.openedAt,
						).toLocaleString()}
					</div>
					{#if entry === entries[0] && result}
						<p class="mt-1 text-sm" role="status">{result}</p>
					{/if}
				{/if}
				<div class="text-xs text-muted-foreground">
					{entry.kind === "once"
						? "View once"
						: entry.kind === "timed"
							? "Timed"
							: "Album"} · {new Date(entry.timestamp).toLocaleDateString()}
				</div>
			</div>
			<span class="text-sm font-medium">Open chat ›</span>
		</a>
	{:else}
		<p class="py-8 text-center text-sm text-muted-foreground">
			No matching shares in your chat history.
		</p>
	{/each}
</div>
