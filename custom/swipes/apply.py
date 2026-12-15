"""Add the optional swipe view to the existing Browse screen."""
from pathlib import Path
import subprocess
import sys

root = Path(sys.argv[1]).resolve()
here = Path(__file__).resolve().parent
browse = root / "src/routes/(protected)/(navbar)/(root)"
page = browse / "+page.svelte"
bar = browse / "top-bar/TopBar.svelte"
grid = browse / "Grid.svelte"
tile = browse / "GridProfileMiniCard.svelte"
changes = {}


def replace(path, before, after):
    text = changes.get(path, path.read_text(encoding="utf-8"))
    if text.count(before) != 1:
        raise RuntimeError(f"Unexpected Browse source in {path.name}: {before[:60]}")
    changes[path] = text.replace(before, after, 1)


replace(page, 'import Grid from "./Grid.svelte";', '''import Grid from "./Grid.svelte";
	import SwipeDeck from "./SwipeDeck.svelte";
	let swiping = $state(false);''')
replace(page, '<TopBar collapsed={headerCollapsed} />', '''<TopBar collapsed={!swiping && headerCollapsed} {swiping}
				onmode={() => { showHeader(); swiping = !swiping; }} />
			{#if swiping}
				<SwipeDeck />
			{/if}''')
replace(page, '{#if !gridState.loading', '{#if !swiping && !gridState.loading')
replace(page, 'data-slot="grid-scroller"', '''data-slot="grid-scroller"
				inert={swiping}
				style:visibility={swiping ? "hidden" : undefined}''')
replace(page, '{#if !headerCollapsed}', '{#if !swiping && !headerCollapsed}')
replace(page, '<ScrollToTopButton', '{#if !swiping}\n			<ScrollToTopButton')
replace(page, '\n		</main>', '\n			{/if}\n		</main>')
replace(bar, 'let { collapsed = false }: { collapsed?: boolean } = $props();', '''import { getLocale } from "#lib/i18n/index.ts";
	import { swipeLabels } from "../swipe-deck.ts";
	let { collapsed = false, swiping = false, onmode }: {
		collapsed?: boolean; swiping?: boolean; onmode?: () => void;
	} = $props();
	const labels = $derived(swipeLabels(getLocale()));''')
replace(bar, '<LocationChange wide /></div>', '''<LocationChange wide /></div>
			{#if onmode}
				<button type="button" aria-label={labels.swipes} aria-pressed={swiping}
					class="relative flex h-9 shrink-0 items-center rounded-full bg-secondary px-3 text-sm font-semibold before:absolute before:-inset-y-1"
					onclick={onmode}>
					{swiping ? labels.grid : labels.swipes}
				</button>
			{/if}''')
replace(grid, 'const PAGE_SKELETONS = 20;', '''import { neighbourMeans } from "./swipe-deck.ts";
	const estimates = $derived(neighbourMeans(gridState.profiles));
	const PAGE_SKELETONS = 20;''')
replace(grid, 'distance={item.distance}', 'distance={item.distance} estimate={estimates.get(item.id)}')
replace(tile, 'let {\n		id,', '''import DistanceFormatted from "#lib/components/profile/DistanceFormatted.svelte";
	import { getLocale } from "#lib/i18n/index.ts";
	import { swipeLabels } from "./swipe-deck.ts";
	let {
		estimate,
		id,''')
replace(tile, 'id: number;', 'id: number;\n		estimate?: number;')
replace(tile, '\n	/>\n</a>', '''
	>
		{#snippet overlay()}
			{#if distance === null && estimate !== undefined}
				<span class="profile-card-distance absolute top-1 right-1.5" title={swipeLabels(getLocale()).estimate}>
					≈<DistanceFormatted distance={estimate} />
				</span>
			{/if}
		{/snippet}
	</ProfileMiniCard>
</a>''')
for name in ("SwipeDeck.svelte", "swipe-deck.ts", "swipe-deck.svelte.test.ts"):
    target = browse / name
    if target.exists():
        raise RuntimeError(f"Swipe source already present: {name}")
    changes[target] = (here / name).read_text(encoding="utf-8")
for path, text in changes.items():
    path.write_text(text, encoding="utf-8", newline="\n")
subprocess.run(["git", "-C", str(root), "add", "--",
                *(str(p.relative_to(root)) for p in changes)], check=True)
