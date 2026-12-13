from pathlib import Path
import subprocess, sys, shutil

ROOT = Path(sys.argv[1]).resolve()
HERE = Path(__file__).resolve().parent
BASE = '56367b2a1a554c474d06cb503ea054ad03904b5a'
assert subprocess.check_output(['git','-C',str(ROOT),'rev-parse','HEAD'], text=True).strip() == BASE, 'Unexpected upstream commit'

def replace(text, old, new):
    if text.count(old) != 1:
        raise RuntimeError(f'Expected exactly one match: {old[:160]!r}')
    return text.replace(old, new, 1)

state = ROOT/'src/lib/grid/grid-state.svelte.ts'
grid = ROOT/'src/routes/(protected)/(navbar)/(root)/Grid.svelte'
page = ROOT/'src/routes/(protected)/(navbar)/(root)/+page.svelte'
s = state.read_text()
s = replace(s, 'import { dedupeGridProfiles, indexProfilesById } from "./grid-profiles";', 'import { dedupeGridProfiles, indexProfilesById } from "./grid-profiles";\nimport { filterNearby, preserveOrder, sortNearest } from "./nearby.ts";')
s = replace(s, '\treadonly profiles: GridProfile[] = $derived(dedupeGridProfiles(this.items));', '''\tnearbySort = $state(true);
\tmaxDistance = $state<number | null>(null);
\tincludeUnknownDistance = $state(true);
\treadonly customFiltering = $derived(this.maxDistance !== null || !this.includeUnknownDistance);
\treadonly profiles: GridProfile[] = $derived(filterNearby(dedupeGridProfiles(this.items), this.maxDistance, this.includeUnknownDistance));

\tsetNearbySort(enabled: boolean): void {
\t\tif (this.nearbySort === enabled) return;
\t\tthis.nearbySort = enabled;
\t\tif (enabled) this.items = sortNearest(this.items);
\t\telse this.retry();
\t}
'''.rstrip())
s = replace(s, 'if (this.profileById(profileId)?.type !== "rendered") return;', 'if (!this.items.some((item) => item.id === profileId && item.type === "rendered")) return;')
s = replace(s, 'if (this.indexInProfiles(profileId) === -1) return;', 'if (!this.items.some((item) => item.id === profileId)) return;')
s = replace(s, '\t\tthis.filters.reset();', '\t\tthis.filters.reset();\n\t\tthis.nearbySort = true;\n\t\tthis.maxDistance = null;\n\t\tthis.includeUnknownDistance = true;')
s = replace(s, '''\t\tthis.items = [
\t\t\t...this.items,
\t\t\t...result.items.filter((item) => !loadedIds.has(item.id)),
\t\t];''', '''\t\tconst newItems = result.items.filter((item) => !loadedIds.has(item.id));
\t\tthis.items = [...this.items, ...(this.nearbySort ? sortNearest(newItems) : newItems)];''')
s = replace(s, '\t\t\tthis.items = [...result.items, ...laterPages];', '''\t\t\tconst refreshedItems = dedupeGridProfiles([...result.items, ...laterPages]);
\t\t\tthis.items = !this.nearbySort ? refreshedItems :
\t\t\t\topts?.automatic && geohash === requestedGeohash
\t\t\t\t\t? preserveOrder(this.items, refreshedItems)
\t\t\t\t\t: sortNearest(refreshedItems);''')
g = grid.read_text()
g = replace(g, '\t\t<EmptyGrid />', '''\t\t{#if gridState.customFiltering}
\t\t\t<p class="p-4 text-center text-sm">No matching profiles in the loaded results. Change the filters or load more below.</p>
\t\t{:else}
\t\t\t<EmptyGrid />
\t\t{/if}''')
g = replace(g, '''\t\t<PagingSentinel
\t\t\tpaging={gridState.paging}
\t\t\tclass="pointer-events-none absolute inset-x-0 bottom-0 h-px"
\t\t/>''', '''\t\t{#if gridState.customFiltering}
\t\t\t<button type="button" class="m-3 rounded border p-3 text-sm" disabled={gridState.paging.running || gridState.paging.failure !== null} onclick={() => void gridState.paging.run()}>
\t\t\t\t{gridState.paging.running ? "Loading…" : "Load more profiles"}
\t\t\t</button>
\t\t{:else}
\t\t\t<PagingSentinel
\t\t\t\tpaging={gridState.paging}
\t\t\t\tclass="pointer-events-none absolute inset-x-0 bottom-0 h-px"
\t\t\t/>
\t\t{/if}''')
p = page.read_text()
p = replace(p, '\tlet gridContainer: HTMLElement | null = $state(null);', '''\tlet gridContainer: HTMLElement | null = $state(null);

\tfunction resetGridScroll(): void {
\t\tif (gridContainer) gridContainer.scrollTop = 0;
\t\tgridState.scrollY = 0;
\t}
'''.rstrip())
p = replace(p, '\t\t\t\t\t<Grid bind:this={grid} {geohash} />', '''\t\t\t\t\t<div class="flex flex-col gap-2 rounded-lg border p-3 text-sm" data-slot="custom-nearby-controls">
\t\t\t\t\t\t<label class="flex items-center justify-between gap-2">
\t\t\t\t\t\t\t<span>Sort by</span>
\t\t\t\t\t\t\t<select class="rounded border bg-transparent p-2" value={gridState.nearbySort ? "nearest" : "server"} onchange={(event) => { gridState.setNearbySort(event.currentTarget.value === "nearest"); resetGridScroll(); }}>
\t\t\t\t\t\t\t\t<option value="nearest">Nearest first</option>
\t\t\t\t\t\t\t\t<option value="server">Standard</option>
\t\t\t\t\t\t\t</select>
\t\t\t\t\t\t</label>
\t\t\t\t\t\t<label class="flex items-center justify-between gap-2">
\t\t\t\t\t\t\t<span>Maximum distance</span>
\t\t\t\t\t\t\t<select class="rounded border bg-transparent p-2" value={String(gridState.maxDistance ?? "all")} onchange={(event) => { const value = event.currentTarget.value; gridState.maxDistance = value === "all" ? null : Number(value); resetGridScroll(); }}>
\t\t\t\t\t\t\t\t<option value="all">Any</option>
\t\t\t\t\t\t\t\t{#each [1, 3, 5, 10, 20, 50] as km (km)}
\t\t\t\t\t\t\t\t\t<option value={String(km * 1000)}>{km} km</option>
\t\t\t\t\t\t\t\t{/each}
\t\t\t\t\t\t\t</select>
\t\t\t\t\t\t</label>
\t\t\t\t\t\t<label class="flex items-center gap-2">
\t\t\t\t\t\t\t<input type="checkbox" checked={gridState.includeUnknownDistance} onchange={(event) => { gridState.includeUnknownDistance = event.currentTarget.checked; resetGridScroll(); }} />
\t\t\t\t\t\t\tShow unknown distances
\t\t\t\t\t\t</label>
\t\t\t\t\t\t<p class="text-xs opacity-70">Sorts loaded pages only. Pull down to refresh. Filters use reported distances, not estimated locations.</p>
\t\t\t\t\t</div>
\t\t\t\t\t<Grid bind:this={grid} {geohash} />''')
for path in (state.parent/'nearby.ts', state.parent/'nearby.check.ts'):
    if path.exists(): raise RuntimeError(f'File already exists: {path}')
for path, data in [(state,s),(grid,g),(page,p)]: path.write_text(data)
for filename in ('nearby.ts','nearby.check.ts'):
    shutil.copyfile(HERE/filename, state.parent/filename)
print('Applied custom nearby grid to pinned source.')
