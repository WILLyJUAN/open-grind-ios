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
	const descriptions = $derived(ru ? ["Привычный интерфейс", "Светлый: профиль по центру, компактные сообщения", "Тёмный: аватары, группы сообщений, единая панель"]
		: es ? ["Interfaz habitual", "Claro: perfil centrado, chat compacto", "Oscuro: avatares, grupos, barra integrada"]
		: ["Familiar interface", "Light: centered profile, compact chat", "Dark: avatars, grouped messages, integrated composer"]);
	function choose(value: AppStyle) { selected = value; selectStyle(value); }
</script>

<section class="space-y-3 px-4 py-3" aria-label={ru ? "Стиль приложения" : es ? "Estilo de la app" : "App style"}>
	<h2 class="font-semibold">{ru ? "Стиль приложения" : es ? "Estilo de la app" : "App style"}</h2>
	<div class="grid grid-cols-3 gap-2">
		{#each STYLES as style, i (style)}
			<button type="button" aria-pressed={selected === style} onclick={() => choose(style)}
				class={["flex min-w-0 flex-col gap-2 rounded-xl border p-2 text-left", selected === style ? "border-primary bg-primary/10" : "border-border bg-card"]}>
				<div class="mini" class:mini-original={style === "original"} class:mini-classic-ios={style === "classic-ios"} class:mini-social={style === "social"} aria-hidden="true">
					<div class="mini-head"><i></i><b></b><em></em></div>
					<div class="mini-body">
						<div class="mini-in"><i></i><b></b></div>
						<div class="mini-out"><b></b></div>
						<div class="mini-in"><i></i><b></b></div>
						<div class="mini-media"><b></b></div>
					</div>
					<div class="mini-composer"><i></i><b></b><em></em></div>
				</div>
				<span class="text-xs font-semibold wrap-anywhere">{names[i]}</span>
				<span class="text-2xs text-muted-foreground wrap-anywhere">{descriptions[i]}</span>
			</button>
		{/each}
	</div>
</section>

<style>
	.mini { height: 132px; min-width: 0; display: flex; flex-direction: column; overflow: hidden; border-radius: 10px; border: 1px solid #8884; padding: 4px; gap: 5px; background: var(--mini-bg); }
	.mini-original { --mini-bg: #161616; --mini-in: #ffd339; --mini-out: #5dd2ff; --mini-ui: #4a4a4a; --mini-avatar: #686868; }
	.mini-classic-ios { --mini-bg: #fff; --mini-in: #e7e9ef; --mini-out: #0877e9; --mini-ui: #c9cdd7; --mini-avatar: #929db3; }
	.mini-social { --mini-bg: #100f14; --mini-in: #36333c; --mini-out: #a345cb; --mini-ui: #48404e; --mini-avatar: #9e6aa8; }
	.mini-head { flex: none; height: 19px; display: flex; align-items: center; gap: 3px; border-bottom: 1px solid var(--mini-ui); }
	.mini-head i, .mini-in i, .mini-composer i { width: 9px; height: 9px; border-radius: 50%; background: var(--mini-avatar); flex: none; }
	.mini-head b { height: 3px; width: 31%; border-radius: 3px; background: var(--mini-ui); }
	.mini-head em { height: 4px; width: 16%; margin-inline-start: auto; background: var(--mini-out); border-radius: 3px; }
	.mini-classic-ios .mini-head { height: 30px; flex-direction: column; justify-content: center; }
	.mini-classic-ios .mini-head i { width: 13px; height: 13px; }
	.mini-classic-ios .mini-head em { display: none; }
	.mini-social .mini-head i { outline: 1px solid #b06cce; }
	.mini-body { display: flex; flex: 1; flex-direction: column; gap: 5px; justify-content: center; min-height: 0; }
	.mini-in, .mini-out { display: flex; align-items: flex-end; gap: 3px; }
	.mini-in i { width: 7px; height: 7px; display: none; }
	.mini-social .mini-in i { display: block; }
	.mini-in b, .mini-out b { height: 8px; width: 61%; border-radius: 4px; background: var(--mini-in); }
	.mini-out { justify-content: flex-end; }
	.mini-out b { width: 52%; background: var(--mini-out); }
	.mini-classic-ios .mini-in b { border-bottom-left-radius: 1px; }
	.mini-classic-ios .mini-out b { border-bottom-right-radius: 1px; }
	.mini-media { display: flex; justify-content: flex-end; }
	.mini-media b { width: 48%; height: 17px; background: linear-gradient(145deg, var(--mini-avatar), var(--mini-ui)); border-radius: 5px; }
	.mini-social .mini-media { justify-content: flex-start; padding-left: 10px; }
	.mini-social .mini-media b { width: 76%; height: 20px; }
	.mini-composer { display: flex; height: 12px; flex: none; gap: 3px; align-items: center; }
	.mini-composer i { width: 8px; height: 8px; background: var(--mini-ui); }
	.mini-composer b { flex: 1; min-width: 0; height: 10px; border: 1px solid var(--mini-ui); border-radius: 6px; }
	.mini-composer em { width: 8px; height: 8px; border-radius: 50%; background: var(--mini-out); }
</style>
