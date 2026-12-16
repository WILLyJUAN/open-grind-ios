<script lang="ts">
	import TranslateIcon from "phosphor-svelte/lib/TranslateIcon";
	import { useTranslation, translationLabels } from "./chat-translation.svelte.ts";

	let { value = $bindable(""), disabled }: { value: string; disabled: boolean } = $props();
	const read = useTranslation();
	const chat = $derived(read());
	const labels = $derived(translationLabels());
	let undo = $state<{ before: string; after: string } | null>(null);
	let busy = $state(false);
	let version = 0;

	$effect(() => {
		const source = value;
		const current = chat;
		const enabled = current?.enabled;
		if (!enabled || undo?.after !== source) undo = null;
		busy = false;
		return () => { version++; };
	});

	async function translate() {
		if (busy || !chat?.enabled || disabled) return;
		if (undo && value === undo.after) {
			value = undo.before;
			undo = null;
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
		undo = { before, after };
		value = after;
	}
</script>

{#if chat?.enabled && (undo || /[а-яё]/i.test(value))}
	<button type="button" class="flex min-h-11 items-center gap-2 self-end rounded-full bg-popover px-3 text-sm font-medium"
		disabled={disabled || busy} aria-busy={busy} onpointerdown={(event) => event.preventDefault()}
		onclick={translate}>
		<TranslateIcon class="size-5" />{busy ? "…" : undo ? labels.undo : labels.translate}
	</button>
{/if}
