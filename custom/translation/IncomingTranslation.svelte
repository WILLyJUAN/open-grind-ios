<script lang="ts">
	import { observeIntersection } from "#lib/util/observe-intersection.ts";
	import { useTranslation } from "./chat-translation.svelte.ts";

	let { text, messageId }: { text: string; messageId?: string } = $props();
	const read = useTranslation();
	const chat = $derived(read());
	let anchor = $state<HTMLElement>();
	let output = $state<string | null>(null);

	$effect(() => {
		const current = chat;
		const source = text;
		const id = messageId;
		output = null;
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
</script>

{#if chat?.enabled}
	<span bind:this={anchor} translate="no" class="inline-block w-px" aria-hidden="true"></span>
	{#if output}
		<span lang="ru" dir="auto" translate="no"
			class="mt-1 block border-t border-black/20 pt-1 text-sm wrap-anywhere whitespace-pre-wrap">{output}</span>
	{/if}
{/if}
