<script lang="ts">
	import { onDestroy, untrack } from "svelte";
	import { invoke } from "@tauri-apps/api/core";
	import { toast } from "svelte-sonner";
	import { currentPlatform } from "#lib/platform/os.ts";
	import { getSingleMessage } from "#lib/api/messaging/messages.ts";
	import { fetchExternal } from "#lib/api/transport.ts";
	import type { AudioMessage } from "#lib/model/messaging/messages.ts";
	import { formatVoiceTime, voiceContentType, voiceBlob, voiceLabels, voiceError, recognizeVoice, MAX_VOICE_BYTES, type SpeechLanguage } from "../../voice/voice-tools.ts";
	import MessageBubble from "./MessageBubble.svelte";

	let { message, conversationId, messageId, delivered }: {
		message: AudioMessage["body"]; conversationId: string; messageId: string; delivered: boolean;
	} = $props();
	const labels = $derived(voiceLabels());
	const supported = $derived(!__DEMO__ && currentPlatform() === "ios");
	let busy = $state(false);
	let expired = $state(false);
	let src = $state("");
	let player = $state<HTMLAudioElement>();
	let bytes: Uint8Array | null = null;
	let mime = "audio/mp4";
	let original = $state("");
	let translated = $state("");
	let showOriginal = $state(false);
	let language = $state<SpeechLanguage>("es");
	let revision = 0;
	let expiry: ReturnType<typeof setTimeout> | undefined;
	let deadline: number | null = null;
	let alive = true;

	function clear() {
		revision++;
		if (expiry !== undefined) clearTimeout(expiry);
		expiry = undefined;
		deadline = null;
		if (player) player.pause();
		if (src) URL.revokeObjectURL(src);
		src = "";
		bytes = null;
		original = "";
		translated = "";
		showOriginal = false;
		busy = false;
	}
	function setExpiry(value: number | null) {
		if (expiry !== undefined) clearTimeout(expiry);
		expiry = undefined;
		deadline = value;
		expired = value !== null && value <= Date.now();
		if (expired) { clear(); return; }
		if (value !== null) expiry = setTimeout(() => {
			if (Date.now() >= value) { clear(); expired = true; }
			else setExpiry(value);
		}, Math.min(2147483647, Math.max(1, value - Date.now())));
	}
	onDestroy(() => { alive = false; clear(); });
	$effect(() => {
		const id = messageId;
		const expiration = message.expiresAt;
		void id;
		untrack(() => { clear(); setExpiry(expiration); });
	});
	function available(id: number) {
		return alive && revision === id && !expired && (deadline === null || deadline > Date.now());
	}
	async function load(id: number) {
		if (!available(id)) return false;
		const response = await getSingleMessage({ conversationId, messageId });
		const item = response.message;
		if (!available(id)) return false;
		if (item.type !== "Audio" || item.unsent || !item.body.url.startsWith("https://")) throw new Error("unavailable");
		setExpiry(item.body.expiresAt);
		if (!available(id)) return false;
		const audio = await fetchExternal({ url: new URL(item.body.url) });
		audio.assertOk();
		const content = audio.bytes();
		if (audio.status !== 200 || !content.length || content.length > MAX_VOICE_BYTES) throw new Error("unavailable");
		if (!available(id)) return false;
		mime = voiceContentType(item.body.contentType);
		bytes = content;
		if (src) URL.revokeObjectURL(src);
		src = URL.createObjectURL(voiceBlob(content, mime));
		return true;
	}
	async function openAudio() {
		if (busy || expired || !delivered) return;
		const id = revision;
		busy = true;
		try { await load(id); }
		catch { if (available(id)) toast.error(labels.expired); }
		finally { if (available(id)) busy = false; }
	}
	async function transcribe() {
		if (busy || expired || !delivered || !supported) return;
		const id = revision;
		const source = language;
		busy = true;
		try {
			// Refresh the server message before reading its currently authorized audio.
			if (!(await load(id)) || !bytes || !available(id)) return;
			const text = await recognizeVoice(bytes, mime, source);
			if (!available(id)) return;
			original = text;
			translated = "";
			showOriginal = false;
			if (source !== "ru") {
				try {
					const result = await invoke<string[]>("translate_chat", { texts: [text], source });
					if (available(id)) translated = result[0] ?? "";
				} catch { if (available(id)) toast.error(labels.translationFailed); }
			}
		} catch (error) {
			if (available(id)) toast.error(voiceError(error));
		} finally { if (available(id)) busy = false; }
	}
</script>

<MessageBubble tone="sent">
	<div class="flex min-w-0 max-w-64 flex-col gap-2">
		<div class="flex items-center justify-between gap-3 text-sm font-medium">
			<span>{labels.voice}</span><span class="text-xs tabular-nums opacity-70">{formatVoiceTime((message.length ?? 0) / 1000)}</span>
		</div>
		{#if expired}
			<span class="text-xs opacity-70">{labels.expired}</span>
		{:else if delivered}
			{#if src}
				<audio bind:this={player} controls {src} preload="metadata" class="h-10 w-full"></audio>
			{:else}
				<button type="button" class="rounded-md border border-current/20 px-2 py-2 text-xs" disabled={busy} onclick={openAudio}>{busy ? "…" : labels.play}</button>
			{/if}
			{#if supported}
				<div class="flex flex-wrap items-center gap-2">
					<select aria-label={labels.language} bind:value={language} disabled={busy}
						class="rounded-md border border-current/20 bg-transparent p-1 text-xs">
						<option value="es">ES</option><option value="en">EN</option><option value="ru">RU</option>
					</select>
					<button type="button" class="rounded-md border border-current/20 px-2 py-1.5 text-xs" disabled={busy} onclick={transcribe}>{busy ? "…" : labels.transcribe}</button>
				</div>
				{#if original}
					{#if translated}
						<button type="button" class="text-left text-2xs font-semibold underline" onclick={() => showOriginal = !showOriginal}>
							{showOriginal ? labels.showTranslation : labels.original}
						</button>
					{/if}
					<span dir="auto" translate="no" class="whitespace-pre-wrap wrap-anywhere text-sm">{translated && !showOriginal ? translated : original}</span>
				{/if}
			{/if}
		{/if}
	</div>
</MessageBubble>
