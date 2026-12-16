<script lang="ts">
	import { provideTranslation, type ChatTranslation } from "./chat-translation.svelte.ts";
	import TranslationSwitch from "./TranslationSwitch.svelte";
	import IncomingTranslation from "./IncomingTranslation.svelte";
	import DraftTranslation from "./DraftTranslation.svelte";
	let { chat }: { chat: ChatTranslation } = $props();
	provideTranslation(() => chat);
	let value = $state("");
</script>

<TranslationSwitch />
<IncomingTranslation text="q onda bb, tns lugar?" />
<textarea aria-label="Draft" bind:value></textarea>
<DraftTranslation bind:value disabled={false} />
