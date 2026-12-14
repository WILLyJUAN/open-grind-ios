<script lang="ts">
	import { goto } from "$app/navigation";
	import ImagesIcon from "phosphor-svelte/lib/ImagesIcon";
	import ProhibitIcon from "phosphor-svelte/lib/ProhibitIcon";
	import { onDestroy, untrack } from "svelte";
	import { accountEpoch, isAccountEpochCurrent } from "#lib/api/account-caches.ts";
	import { blockUser } from "#lib/api/browse/blocks.ts";
	import { preferencesLoaded, preferencesSnapshot } from "#lib/app-data/preferences.svelte.ts";
	import { isProfileViewable, onProfileViewabilityChange } from "#lib/api/users/profile-viewability.ts";
	import MatureContentCover from "#lib/components/mature-content/MatureContentCover.svelte";
	import { matureContentCovered } from "#lib/components/mature-content/mature-content.ts";
	import "#lib/chat/local-attachments.ts";
	import { getConversations } from "#lib/chat/conversations-context.svelte.ts";
	import { showBlockFailure } from "#lib/components/report/block-failure.ts";
	import MediaImage from "#lib/components/shared/MediaImage.svelte";
	import * as Dialog from "#lib/components/ui/dialog/index.ts";
	import * as AlertDialog from "#lib/components/ui/alert-dialog/index.ts";
	import { getLocale, t } from "#lib/i18n/index.ts";
	import { proxyMediaUrl } from "#lib/util/media.ts";
	import type { ConversationState } from "../conversation-state.svelte";
	import { directChatPhotos } from "./chat-attachments.ts";

	let { state: chat, peerId }: { state: ConversationState; peerId: number } = $props();
	const messages = {
		en: ["Attachments", "Photos sent directly in this chat. Albums and one-time photos aren’t included.", "No photos on the loaded pages.", "Load older photos", "Loading…", "Could not verify access. Try again.", "Back to attachments", "Block this profile?"],
		es: ["Archivos adjuntos", "Fotos enviadas directamente en este chat. No incluye álbumes ni fotos de una sola vista.", "No hay fotos en las páginas cargadas.", "Cargar fotos anteriores", "Cargando…", "No se pudo verificar el acceso. Inténtalo de nuevo.", "Volver a los adjuntos", "¿Bloquear este perfil?"],
		ru: ["Вложения", "Фото, отправленные прямо в этот чат. Без альбомов и одноразовых фото.", "В загруженных сообщениях нет фото.", "Загрузить более старые фото", "Загрузка…", "Не удалось проверить доступ. Попробуйте снова.", "Вернуться к вложениям", "Заблокировать этот профиль?"],
	} as const;
	const labels = $derived(messages[getLocale().toLowerCase().startsWith("ru") ? "ru" : getLocale().toLowerCase().startsWith("es") ? "es" : "en"]);
	const epoch = accountEpoch();
	const conversations = getConversations();
	let destroyed = false;
	let available = $state(untrack(() => isProfileViewable(peerId)));
	let gallery = $state(false);
	let blockDialog = $state(false);
	let blockTrigger: HTMLButtonElement | undefined = $state();
	let blocking = $state(false);
	let verifying = $state(false);
	let verified = $state(false);
	let failed = $state(false);
	let end = $state(false);
	let selectedId = $state<string | null>(null);
	let openId = 0;
	const active = () => !destroyed && !chat.destroyed && isAccountEpochCurrent(epoch);
	const allowed = () => active() && available && chat.profile?.profileId === peerId && chat.error === null;
	const unsubscribe = onProfileViewabilityChange(({ profileId, viewable }) => {
		if (profileId !== peerId) return;
		available = viewable;
		if (!viewable) {
			gallery = false;
			selectedId = null;
		}
	});
	onDestroy(() => { destroyed = true; unsubscribe(); });

	$effect(() => {
		if (chat.error !== null || !available) {
			selectedId = null;
			verified = false;
		}
	});
	const photos = $derived(verified && gallery && allowed()
		? directChatPhotos(chat.messages, { chatId: chat.conversationId, ownId: chat.ourProfileId, peerId })
		: []);
	const selected = $derived(photos.find((m) => m.messageId === selectedId));
	const covered = (senderId: number) => senderId !== chat.ourProfileId && matureContentCovered();

	async function verify() {
		const id = ++openId;
		verified = failed = false;
		if (!allowed()) { failed = true; return; }
		verifying = true;
		try {
			// The chat already owns this history. Await its normal authenticated refresh.
			const deadline = Date.now() + 8000;
			while (chat.refreshing && gallery && active() && id === openId && Date.now() < deadline) {
				await new Promise<void>((resolve) => setTimeout(resolve, 80));
			}
			if (id !== openId || !gallery || !active()) return;
			if (chat.refreshing || !allowed()) { failed = true; return; }
			await chat.refresh();
			if (id !== openId || !gallery || !active()) return;
			verified = allowed() && !chat.refreshFailed;
			failed = !verified;
		} catch {
			if (id === openId && gallery && active()) failed = true;
		} finally {
			if (id === openId) verifying = false;
		}
	}
	function galleryChanged(open: boolean) {
		gallery = open;
		selectedId = null;
		end = false;
		if (open) void verify();
		else {
			openId++;
			verified = verifying = failed = false;
		}
	}
	async function older() {
		const key = chat.pageKey;
		if (!verified || !gallery || !allowed() || chat.loadingMore || key === null) return;
		let committed = false;
		await chat.loadMore({ commit: (apply) => { apply(); committed = true; } });
		if (!gallery || !allowed()) return;
		end = committed && chat.pageKey === key;
	}
	async function block() {
		if (blocking || !allowed() || peerId === chat.ourProfileId) return;
		blocking = true;
		try {
			await blockUser({ profileId: peerId });
			if (!active()) return;
			// The canonical block function checks the server list before it changes viewability.
			if (!isProfileViewable(peerId)) {
				blockDialog = false;
				gallery = false;
				conversations.remove(chat.conversationId);
				await goto("/chat");
			}
		} catch (e) {
			if (active()) showBlockFailure(e);
		} finally {
			if (active()) blocking = false;
		}
	}
</script>

<button type="button" class="flex min-h-11 min-w-11 shrink-0 items-center justify-center rounded-full"
	aria-label={t("profile.topNav.actionsMenu.block")} title={t("profile.topNav.actionsMenu.block")}
	disabled={!available || blocking || peerId === chat.ourProfileId || chat.error !== null}
	bind:this={blockTrigger}
	onclick={() => {
		if (blocking || !allowed()) return;
		if (!preferencesLoaded() || preferencesSnapshot().confirmQuickBlock) blockDialog = true;
		else void block();
	}}>
	<ProhibitIcon class="size-6 text-destructive" />
</button>
<AlertDialog.Root bind:open={blockDialog}>
	<AlertDialog.Content onCloseAutoFocus={(event) => { if (blockTrigger?.isConnected) { event.preventDefault(); blockTrigger.focus(); } }}>
		<AlertDialog.Header>
			<AlertDialog.Title>{labels[7]}</AlertDialog.Title>
			<AlertDialog.Description>{chat.profile?.name ?? t("profile.topNav.actionsMenu.block")}</AlertDialog.Description>
		</AlertDialog.Header>
		<AlertDialog.Footer>
			<AlertDialog.Cancel disabled={blocking}>{t("common.actions.cancel")}</AlertDialog.Cancel>
			<button type="button" class="min-h-11 rounded-full bg-destructive px-4 font-semibold text-white"
				disabled={blocking || !available} onclick={() => void block()}>
				{blocking ? labels[4] : t("profile.topNav.actionsMenu.block")}
			</button>
		</AlertDialog.Footer>
	</AlertDialog.Content>
</AlertDialog.Root>

<Dialog.Root open={gallery} onOpenChange={galleryChanged}>
	<Dialog.Trigger class="me-2 flex min-h-11 min-w-11 shrink-0 items-center justify-center rounded-full"
		aria-label={labels[0]} title={labels[0]} disabled={!available || chat.loading || chat.error !== null}>
		<ImagesIcon class="size-6" />
	</Dialog.Trigger>
	{#if gallery && available}
		<Dialog.Content showCloseButton class="gap-3 sm:max-w-lg">
			<Dialog.Header class="pe-10">
				<Dialog.Title>{labels[0]}</Dialog.Title>
				<Dialog.Description>{labels[1]}</Dialog.Description>
			</Dialog.Header>
			{#if verifying}
				<p role="status">{labels[4]}</p>
			{:else if failed || chat.error}
				<p role="status">{labels[5]}</p>
			{:else if selected && !covered(selected.senderId)}
				<button type="button" class="min-h-11 justify-self-start rounded-full bg-secondary px-4"
					onclick={() => (selectedId = null)}>{labels[6]}</button>
				<MediaImage src={proxyMediaUrl(selected.body.url)} alt={t("chat.messagePreview.photo")}
					class="w-full max-h-[60dvh] rounded-lg bg-muted" fit="contain"
					onexpired={() => chat.dynamicRefresh.renewMedia()} />
			{:else if verified}
				<div class="grid grid-cols-3 gap-2">
					{#each photos as photo (photo.messageId)}
						{#if covered(photo.senderId)}
							<div class="relative aspect-square overflow-hidden rounded-lg">
								<MatureContentCover compact />
							</div>
						{:else}
							<button type="button" class="relative aspect-square overflow-hidden rounded-lg bg-muted"
								onclick={() => (selectedId = photo.messageId)} aria-label={t("chat.messagePreview.photo")}>
								<MediaImage src={proxyMediaUrl(photo.body.url)} class="size-full"
									loading="lazy" skeleton onexpired={() => chat.dynamicRefresh.renewMedia()} />
							</button>
						{/if}
					{:else}
						<p class="col-span-3 text-muted-foreground">{labels[2]}</p>
					{/each}
				</div>
				{#if chat.pageKey !== null && !end}
					<button type="button" class="min-h-11 rounded-full bg-secondary px-4"
						disabled={chat.loadingMore} onclick={() => void older()}>
						{chat.loadingMore ? labels[4] : labels[3]}
					</button>
				{/if}
			{/if}
		</Dialog.Content>
	{/if}
</Dialog.Root>
