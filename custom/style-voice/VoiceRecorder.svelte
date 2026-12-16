<script lang="ts">
	import { onDestroy } from "svelte";
	import { toast } from "svelte-sonner";
	import MicrophoneIcon from "phosphor-svelte/lib/MicrophoneIcon";
	import PrimaryComposerButton from "#lib/components/shared/PrimaryComposerButton.svelte";
	import { currentPlatform } from "#lib/platform/os.ts";
	import { signedInProfileId } from "#lib/api/current-session.ts";
	import { getMessageComposerContext } from "../message-composer-context.svelte";
	import { formatVoiceTime, voiceLabels, voiceTool, voiceError, recordedBytes, voiceBlob, uploadVoice, MAX_RECORD_SECONDS } from "../../voice/voice-tools.ts";

	const composer = getMessageComposerContext();
	const labels = $derived(voiceLabels());
	const supported = $derived(!__DEMO__ && currentPlatform() === "ios");
	type Phase = "idle" | "starting" | "recording" | "finishing" | "preview" | "sending";
	let phase = $state<Phase>("idle");
	let seconds = $state(0);
	let bars = $state<number[]>(Array.from({ length: 20 }, () => 0.07));
	let preview = $state("");
	let data = "";
	let durationMs = 0;
	let owner = "";
	let chatId = "";
	let profileId: number | null = null;
	let epoch = 0;
	let alive = true;
	let polling = false;
	let startX: number | null = null;
	let timer: ReturnType<typeof setInterval> | undefined;

	function stopTimer() {
		if (timer !== undefined) clearInterval(timer);
		timer = undefined;
	}
	function clearPreview() {
		if (preview) URL.revokeObjectURL(preview);
		preview = "";
		data = "";
		durationMs = 0;
	}
	function cancel() {
		epoch++;
		stopTimer();
		const previous = owner;
		owner = "";
		clearPreview();
		phase = "idle";
		if (previous && supported) void voiceTool("cancel", { owner: previous }).catch(() => {});
	}
	onDestroy(() => { alive = false; cancel(); });
	$effect(() => {
		const current = composer().conversationId;
		if (chatId && current !== chatId) cancel();
	});
	$effect(() => {
		if (!supported) return;
		const hide = () => {
			if (document.hidden && (phase === "recording" || phase === "starting" || phase === "finishing")) cancel();
		};
		document.addEventListener("visibilitychange", hide);
		return () => document.removeEventListener("visibilitychange", hide);
	});

	async function begin() {
		if (!supported || phase !== "idle" || composer().disabled) return;
		const id = ++epoch;
		owner = crypto.randomUUID();
		const token = owner;
		chatId = composer().conversationId;
		phase = "starting";
		try {
			profileId = await signedInProfileId();
			if (!alive || epoch !== id || composer().conversationId !== chatId || profileId === null) {
				if (alive && epoch === id) cancel();
				return;
			}
			await voiceTool("start", { owner: token });
			if (!alive || epoch !== id || composer().conversationId !== chatId) {
				void voiceTool("cancel", { owner: token }).catch(() => {});
				return;
			}
			seconds = 0;
			bars = Array.from({ length: 20 }, () => 0.07);
			phase = "recording";
			const started = Date.now();
			timer = setInterval(() => {
				if (!alive || epoch !== id || phase !== "recording") return;
				seconds = Math.min(MAX_RECORD_SECONDS, (Date.now() - started) / 1000);
				if (seconds >= MAX_RECORD_SECONDS) { void finish(); return; }
				if (polling) return;
				polling = true;
				void voiceTool("level", { owner: token }).then((result) => {
					if (epoch !== id || phase !== "recording") return;
					bars = [...bars.slice(1), Math.max(0.07, Math.min(1, result.level ?? 0))];
					if (result.recording === false) void finish();
				}).catch(() => { if (epoch === id) { cancel(); toast.error(labels.unavailable); } })
					.finally(() => { polling = false; });
			}, 200);
		} catch (error) {
			if (alive && epoch === id) { cancel(); toast.error(voiceError(error)); }
		}
	}
	async function finish() {
		if (phase !== "recording") return;
		const id = epoch;
		const token = owner;
		phase = "finishing";
		stopTimer();
		try {
			const result = await voiceTool("stop", { owner: token });
			if (!alive || epoch !== id) return;
			if (!result.data || !result.durationMs) throw new Error("invalid");
			const bytes = recordedBytes(result.data);
			data = result.data;
			durationMs = result.durationMs;
			preview = URL.createObjectURL(voiceBlob(bytes, "audio/mp4"));
			seconds = durationMs / 1000;
			phase = "preview";
		} catch (error) {
			if (alive && epoch === id) { cancel(); toast.error(voiceError(error)); }
		}
	}
	async function send() {
		if (phase !== "preview" || !data || profileId === null || composer().disabled) return;
		const id = epoch;
		const account = profileId;
		const length = Math.min(60000, Math.round(durationMs));
		phase = "sending";
		try {
			const current = await signedInProfileId();
			if (!alive || epoch !== id || current !== account || composer().conversationId !== chatId || composer().disabled) {
				if (alive && epoch === id) cancel();
				return;
			}
			const item = await uploadVoice(data, length, account);
			const after = await signedInProfileId();
			if (!alive || epoch !== id || after !== account || composer().conversationId !== chatId || composer().disabled) {
				if (alive && epoch === id) cancel();
				return;
			}
			await composer().sendMessages([{
				outbound: { type: "Audio", body: { mediaId: item.mediaId } },
				optimistic: { type: "Audio", body: {
					mediaId: item.mediaId, mediaHash: null, url: item.url,
					contentType: "audio/mp4", length, expiresAt: null,
				} },
			}]);
			if (alive && epoch === id) cancel();
		} catch {
			if (alive && epoch === id) { phase = "preview"; toast.error(labels.upload); }
		}
	}
</script>

{#if phase === "idle"}
	<PrimaryComposerButton aria-label={labels.record} disabled={composer().disabled || !supported}
		onclick={begin} class="focus-ring-icon ps-(--icon-start) [--icon-start:0px]">
		{#snippet icon({ ...props })}<MicrophoneIcon weight="fill" {...props} />{/snippet}
	</PrimaryComposerButton>
{:else}
	<div class="absolute inset-x-0 bottom-0 z-30 flex min-h-11 items-center gap-2 rounded-composer border bg-popover p-2 text-sm shadow-sm">
		{#if phase === "starting" || phase === "finishing"}
			<span class="flex-1 text-muted-foreground">{labels.loading}</span>
		{:else if phase === "recording"}
			<span class="size-2 shrink-0 rounded-full bg-red-500" aria-hidden="true"></span>
			<span class="shrink-0 tabular-nums">{formatVoiceTime(seconds)}</span>
			<div role="group" aria-label={labels.swipe} class="flex min-w-0 flex-1 touch-none flex-col items-center"
				onpointerdown={(event) => { startX = event.clientX; event.currentTarget.setPointerCapture(event.pointerId); }}
				onpointerup={(event) => { if (startX !== null && event.clientX - startX < -45) cancel(); startX = null; }}
				onpointercancel={() => { startX = null; }}>
				<div class="flex h-5 w-full items-center justify-center gap-0.5 overflow-hidden" aria-hidden="true">
					{#each bars as bar, i (i)}<span class="w-0.5 shrink-0 rounded-full bg-primary" style:height={Math.max(2, bar * 20) + "px"}></span>{/each}
				</div>
				<span class="text-3xs text-muted-foreground">{labels.swipe}</span>
			</div>
			<button type="button" class="rounded-full bg-primary px-3 py-2 text-xs font-semibold text-primary-foreground" onclick={finish}>{labels.stop}</button>
		{:else}
			<audio controls src={preview} preload="metadata" class="h-9 min-w-0 flex-1"></audio>
			<button type="button" disabled={phase === "sending"} class="rounded-full bg-primary px-3 py-2 text-xs font-semibold text-primary-foreground" onclick={send}>{phase === "sending" ? "…" : labels.send}</button>
		{/if}
		<button type="button" disabled={phase === "sending"} class="shrink-0 rounded-full px-2 py-2 text-xs text-destructive" onclick={cancel}>{labels.cancel}</button>
	</div>
{/if}
