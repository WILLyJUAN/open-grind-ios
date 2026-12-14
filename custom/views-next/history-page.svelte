<script lang="ts">
	import { untrack } from "svelte";
	import CaretLeftIcon from "phosphor-svelte/lib/CaretLeftIcon";
	import { screenRoot } from "#lib/components/navigation/stack/screen-root.ts";
	import PageTitle from "#lib/components/shared/PageTitle.svelte";
	import { goBack } from "#lib/util/history.ts";
	import { getViewsState } from "../(navbar)/interest/views/views-state.svelte";
	import OpenedVisitorHistory from "../(navbar)/interest/views/OpenedVisitorHistory.svelte";

	let { data }: import("./$types").PageProps = $props();
	const views = untrack(() => getViewsState(data.ourProfileId));
</script>

<PageTitle page="Visitor history" />
<main class="screen-nav-host" {@attach screenRoot}>
	<div class="h-full overflow-y-auto overscroll-contain px-safe pt-(--safe-area-top) pb-(--safe-area-bottom)">
		<div class="mx-auto flex max-w-120 flex-col gap-4 px-4 py-3">
			<header class="flex items-center gap-2">
				<button type="button" class="-ms-2 flex size-11 items-center justify-center" aria-label="Back" onclick={() => goBack({fallback:"/"})}><CaretLeftIcon size={23} /></button>
				<h1 class="flex-1 text-xl font-bold">Visitor history</h1>
				<button type="button" class="min-h-11 text-sm font-medium" disabled={views.loading || views.refreshing} onclick={() => void views.refresh()}>Refresh</button>
			</header>
			{#if views.loading}<p role="status">Loading visitors…</p>{/if}
			<OpenedVisitorHistory current={views.historyProfiles} unavailable={views.historyUnavailable || !!views.error} />
		</div>
	</div>
</main>
