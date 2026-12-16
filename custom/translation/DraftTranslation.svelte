<script lang="ts">
	import { untrack } from "svelte";
	import TranslateIcon from "phosphor-svelte/lib/TranslateIcon";
	import { useTranslation, translationLabels, type ChatTranslation } from "./chat-translation.svelte.ts";

	let { value = $bindable(""), disabled, compact = false }: { value: string; disabled: boolean; compact?: boolean } = $props();
	const read = useTranslation();
	const chat = $derived(read());
	const labels = $derived(translationLabels());
	let review = $state<{ before: string; after: string; chat: ChatTranslation } | null>(null);
	let notice = $state("");
	let busy = $state(false);
	let expanded = $state(false);
	let version = 0;
	const canSave = $derived(review !== null && review.chat === chat && value.trim() !== review.after.trim());

	function hasRussian(text: string) {
		return /[а-яё]/iu.test(text.replace(/(?:https?:\/\/|www\.)\S+|[@#]\S+/giu, ""));
	}

	$effect(() => {
		const source = value;
		const current = chat;
		const enabled = current?.enabled;
		const previous = untrack(() => review);
		if (!enabled || !source.trim() || (previous && (previous.chat !== current ||
			(source !== previous.after && hasRussian(source))))) {
			review = null;
		}
		busy = false;
		notice = "";
		return () => { version++; };
	});

	async function translate() {
		if (busy || !chat?.enabled || disabled) return;
		if (review && review.chat === chat) {
			value = review.before;
			review = null;
			return;
		}
		const request = version;
		const current = chat;
		const before = value;
		busy = true;
		const after = await current.translate(before, true);
		if (request !== version) return;
		busy = false;
		if (!after || disabled || current !== chat || !current.enabled || before !== value) return;
		review = { before, after, chat: current };
		value = after;
	}

	function remember() {
		if (disabled || busy || !review || review.chat !== chat || !canSave) return;
		const current = review;
		if (!current.chat.rememberCorrection(current.before, value)) {
			notice = labels.correctionFailed;
			return;
		}
		// The correction was explicitly saved for this exact original, not
		// learned automatically from unrelated edits or sending a message.
		// Clearing review prevents a stale association with a later draft.
		review = null;
		notice = labels.correctionSaved;
	}

	function forget() {
		if (disabled || !chat || !confirm(labels.clearConfirm)) return;
		notice = chat.forgetCorrections() ? labels.correctionsCleared : labels.correctionFailed;
	}
</script>

{#snippet controls()}
{#if chat}
	<div class="flex flex-wrap items-center justify-end gap-1">
		{#if compact}
			<button type="button" role="switch" aria-checked={chat.enabled}
				class="flex min-h-9 items-center gap-1.5 rounded-full px-3 text-xs font-medium"
				disabled={disabled} onclick={() => chat?.toggle()}>{labels.toggle} {chat.enabled ? "✓" : "○"}</button>
		{/if}
		<button type="button" role="switch" aria-checked={chat.autoSend} aria-label={labels.autoSend}
			class={["flex min-h-9 items-center gap-1.5 rounded-full px-3 text-xs font-medium",
				chat.autoSend ? "bg-primary text-primary-foreground" : "bg-popover text-muted-foreground"]}
			disabled={disabled} onpointerdown={(event) => event.preventDefault()} onclick={() => chat?.toggleAutoSend()}>
			<span aria-hidden="true">🇦🇷</span> {labels.autoSend}
		</button>
		{#if chat.enabled && (review || hasRussian(value))}
			<button type="button" class="flex min-h-11 items-center gap-2 self-end rounded-full bg-popover px-3 text-sm font-medium"
				disabled={disabled || busy} aria-busy={busy} onpointerdown={(event) => event.preventDefault()}
				onclick={translate}>
				<TranslateIcon class="size-5" />{busy ? "…" : review ? labels.undo : labels.translate}
			</button>
		{/if}
		{#if chat.enabled && canSave}
			<button type="button" class="min-h-11 rounded-full bg-primary px-3 text-xs font-semibold text-primary-foreground"
				disabled={disabled || busy} onpointerdown={(event) => event.preventDefault()} onclick={remember}>
				{labels.saveCorrection}
			</button>
		{/if}
		{#if chat.correctionCount > 0}
			<button type="button" class="min-h-9 px-2 text-xs text-muted-foreground underline"
				disabled={disabled || busy} onclick={forget}>{labels.clearCorrections} ({chat.correctionCount})</button>
		{/if}
		{#if notice}<span role="status" class="w-full text-right text-xs text-muted-foreground">{notice}</span>{/if}
	</div>
{/if}
{/snippet}

{#if compact && chat}
	<div data-og-translation-control>
		<button type="button" data-og-translate-button data-og-autosend={chat.autoSend}
			aria-label={labels.toggle} aria-expanded={expanded} {disabled}
			onpointerdown={(event) => event.preventDefault()} onclick={() => expanded = !expanded}>
			<TranslateIcon size={23} weight={chat.enabled || chat.autoSend ? "fill" : "regular"} />
		</button>
		{#if expanded}
			<div data-og-translation-popover>
				{@render controls()}
			</div>
		{/if}
	</div>
{:else}
	{@render controls()}
{/if}
