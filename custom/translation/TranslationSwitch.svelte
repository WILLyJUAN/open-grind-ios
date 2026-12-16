<script lang="ts">
	import TranslateIcon from "phosphor-svelte/lib/TranslateIcon";
	import { translationLabels, useTranslation } from "./chat-translation.svelte.ts";

	const read = useTranslation();
	const chat = $derived(read());
	const labels = $derived(translationLabels());
</script>

{#if chat}
	<button type="button" role="switch" aria-checked={chat.enabled}
		aria-label={labels.toggle + " ES/EN → RU"} title={labels.toggle + " ES/EN → RU"}
		class="flex size-11 shrink-0 items-center justify-center rounded-full"
		onclick={() => chat?.toggle()}>
		<span class={["flex size-9 items-center justify-center rounded-full",
			chat.enabled && "bg-primary text-primary-foreground"]}>
			<TranslateIcon class="size-6" weight={chat.enabled ? "fill" : "regular"} />
		</span>
	</button>
{/if}
