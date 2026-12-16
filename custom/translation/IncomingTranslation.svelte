<script lang="ts">
	import { observeIntersection } from "#lib/util/observe-intersection.ts";
	import { translationLabels, useTranslation } from "./chat-translation.svelte.ts";

	let { text, messageId }: { text: string; messageId?: string } = $props();
	const read = useTranslation();
	const chat = $derived(read());
	const labels = $derived(translationLabels());
	let anchor = $state<HTMLElement>();
	let output = $state<string | null>(null);
	let showOriginal = $state(false);
	const translated = $derived(chat?.enabled ? output : null);
	const shown = $derived(translated && !showOriginal ? translated : text);

	$effect(() => {
		const current = chat;
		const source = text;
		const id = messageId;
		if (current && !current.foreground) return;
		output = null;
		showOriginal = false;
		if (!current?.enabled || !anchor) return;
		let active = true;
		const observer = observeIntersection(anchor, {
			once: true,
			handle: async () => {
				const value = await current.translate(source, false, id);
				if (active) output = value;
			},
		});
		return () => { active = false; observer.destroy(); };
	});

	function toggle(event: MouseEvent) {
		if (event.defaultPrevented || !translated) return;
		const selection = window.getSelection();
		if (selection && !selection.isCollapsed) return;
		showOriginal = !showOriginal;
	}
</script>

<span bind:this={anchor} class="block min-w-0" translate="no">
	{#if translated}
		<button type="button" class="block max-w-full cursor-pointer border-0 bg-transparent p-0 text-left font-inherit text-inherit wrap-anywhere whitespace-pre-wrap"
			lang={showOriginal ? undefined : "ru"} dir="auto"
			aria-label={(showOriginal ? labels.showTranslation : labels.showOriginal) + ": " + shown}
			aria-pressed={showOriginal} onclick={toggle}>{shown}</button>
	{:else}
		<span class="wrap-anywhere whitespace-pre-wrap" dir="auto">{text}</span>
	{/if}
</span>
