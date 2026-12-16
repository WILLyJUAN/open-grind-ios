<script lang="ts">
	import { onMount } from "svelte";
	import { getLocale } from "#lib/i18n/index.ts";
	import { STYLES, storedStyle, selectStyle, type AppStyle } from "#lib/app-data/custom-style.ts";

	let selected = $state<AppStyle>("original");
	onMount(() => { selected = storedStyle(); });
	const locale = $derived(getLocale().toLowerCase());
	const ru = $derived(locale.startsWith("ru"));
	const es = $derived(locale.startsWith("es"));
	const names = $derived(ru ? ["Оригинальный", "Классический iOS", "Social"] : es ? ["Original", "iOS clásico", "Social"] : ["Original", "Classic iOS", "Social"]);
	const descriptions = $derived(ru ? ["Текущий дизайн", "Светлый, синие акценты", "Тёмный, розово-фиолетовый"] : es ? ["Diseño actual", "Claro, acentos azules", "Oscuro, rosa y violeta"] : ["Current design", "Light, blue accents", "Dark, pink and purple"]);
	const colors = [["#101010","#ffd339","#5dd2ff"], ["#ffffff","#007aff","#e9e9eb"], ["#0d0d10","#a538d1","#28282d"]];
	function choose(value: AppStyle) { selected = value; selectStyle(value); }
</script>

<section class="space-y-2 px-4 py-3" aria-label={ru ? "Стиль приложения" : es ? "Estilo de la app" : "App style"}>
	<h2 class="font-semibold">{ru ? "Стиль приложения" : es ? "Estilo de la app" : "App style"}</h2>
	<div class="grid grid-cols-3 gap-2">
		{#each STYLES as style, i (style)}
			<button type="button" aria-pressed={selected === style} onclick={() => choose(style)}
				class={["flex min-w-0 flex-col gap-1 rounded-xl border p-2 text-left", selected === style ? "border-primary bg-primary/10" : "border-border bg-card"]}>
				<div class="flex h-14 flex-col justify-center gap-1 rounded-md p-2" style:background={colors[i]?.[0]}>
					<span class="h-3 w-3/4 rounded-full" style:background={colors[i]?.[2]}></span>
					<span class="h-3 w-2/3 self-end rounded-full" style:background={colors[i]?.[1]}></span>
				</div>
				<span class="text-xs font-semibold wrap-anywhere">{names[i]}</span>
				<span class="text-2xs text-muted-foreground wrap-anywhere">{descriptions[i]}</span>
			</button>
		{/each}
	</div>
</section>
