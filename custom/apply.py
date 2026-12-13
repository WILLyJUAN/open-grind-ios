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

# UI v2: all upstream anchors are checked before writing.
ui_files = {}
ui_path = ROOT/"src/routes/(protected)/(navbar)/(root)/+page.svelte"
ui_text = ui_path.read_text()
ui_text = replace(ui_text, "scroll-pt-header-clear-17", "scroll-pt-header-clear-40")
ui_text = replace(ui_text, "gap-4 px-4 pt-header-clear-17 pb-nav-clear", "gap-2 px-0 pt-header-clear-40 pb-nav-clear")
ui_text = replace(ui_text, "\t\t\t<ScrollToTopButton", "\t\t\t<a href=\"/right-now\" class=\"absolute end-4 bottom-[calc(var(--nav-clear)+var(--safe-area-bottom)+1rem)] z-10 flex min-h-12 items-center rounded-full bg-secondary px-5 text-sm font-semibold text-secondary-foreground shadow-lg\">{t(\"shell.navBar.tabs.rightNow\")}</a>\n\t\t\t<ScrollToTopButton")
ui_files[ui_path] = ui_text
ui_path = ROOT/"src/routes/(protected)/(navbar)/(root)/GridFilters.svelte"
ui_text = ui_path.read_text()
ui_text = replace(ui_text, "\tlet filters = $state(gridState.filters.snapshot());", "\tlet filters = $state(gridState.filters.snapshot());\n\tlet nearest = $state(gridState.nearbySort);\n\tlet radius = $state<number | null>(gridState.maxDistance);\n\tlet unknown = $state(gridState.includeUnknownDistance);")
ui_text = replace(ui_text, "\t\t\tfilters = untrack(() => gridState.filters.snapshot());", "\t\t\tfilters = untrack(() => gridState.filters.snapshot());\n\t\t\tnearest = untrack(() => gridState.nearbySort);\n\t\t\tradius = untrack(() => gridState.maxDistance);\n\t\t\tunknown = untrack(() => gridState.includeUnknownDistance);")
ui_text = replace(ui_text, "\t<FilterBoolean id=\"favorite\"", "\t<section class=\"flex flex-col gap-3 pb-3\">\n\t\t<h3 class=\"text-base font-semibold\">Nearby</h3>\n\t\t<label class=\"flex items-center justify-between gap-2\">\n\t\t\t<span>Sort by</span>\n\t\t\t<select class=\"max-w-[60%] rounded-full bg-secondary px-4 py-2 text-sm text-secondary-foreground\" bind:value={nearest}>\n\t\t\t\t<option value={true}>Nearest first</option>\n\t\t\t\t<option value={false}>Standard</option>\n\t\t\t</select>\n\t\t</label>\n\t\t<label class=\"flex items-center justify-between gap-2\">\n\t\t\t<span>Maximum distance</span>\n\t\t\t<select class=\"rounded-full bg-secondary px-4 py-2 text-sm text-secondary-foreground\" bind:value={radius}>\n\t\t\t\t<option value={null}>Any</option>\n\t\t\t\t{#each [1, 3, 5, 10, 20, 50] as km (km)}\n\t\t\t\t\t<option value={km * 1000}>{km} km</option>\n\t\t\t\t{/each}\n\t\t\t</select>\n\t\t</label>\n\t\t<FilterBoolean id=\"nearby-unknown\" bind:checked={unknown}>Show unknown distances</FilterBoolean>\n\t\t<p class=\"text-xs text-muted-foreground\">Uses reported distances for loaded profiles only.</p>\n\t</section>\n\t<FilterBoolean id=\"favorite\"")
ui_text = replace(ui_text, "\t\t\t\t\tgridState.filters.set(filters);", "\t\t\t\t\tgridState.applyNearbyOptions({ nearest, radius, unknown });\n\t\t\t\t\tgridState.filters.set(filters);")
ui_files[ui_path] = ui_text
ui_path = ROOT/"src/routes/(protected)/(navbar)/(root)/top-bar/TopBar.svelte"
ui_text = ui_path.read_text()
ui_text = replace(ui_text, "\timport GridFilters", "\timport { t } from \"#lib/i18n/index.ts\";\n\timport GridFilters")
ui_text = replace(ui_text, "<QuickFiltersBar>\n\t<LocationChange />", "<QuickFiltersBar contentClass=\"gap-2 px-4\">\n\t{#snippet header()}\n\t\t<div class=\"flex flex-col gap-2 px-4\">\n\t\t\t<div class=\"flex h-9 items-center justify-center\">\n\t\t\t\t<span class=\"flex h-full items-center border-b-2 border-foreground px-2 text-lg font-semibold\">{t(\"shell.navBar.tabs.browse\")}</span>\n\t\t\t</div>\n\t\t\t<LocationChange wide />\n\t\t</div>\n\t{/snippet}")
ui_files[ui_path] = ui_text
ui_path = ROOT/"src/lib/components/filters/QuickFiltersBar.svelte"
ui_text = ui_path.read_text()
ui_text = replace(ui_text, "\t\tcontentClass,\n\t\tchildren,", "\t\tcontentClass,\n\t\theader,\n\t\tchildren,")
ui_text = replace(ui_text, "\t\tchildren: import(\"svelte\").Snippet;", "\t\theader?: import(\"svelte\").Snippet;\n\t\tchildren: import(\"svelte\").Snippet;")
ui_text = replace(ui_text, "bgClass=\"bg-linear-to-b from-background to-transparent\"", "bgClass={header ? \"bg-background dark:bg-black\" : \"bg-linear-to-b from-background to-transparent\"}")
ui_text = replace(ui_text, "\t<div\n\t\trole=\"toolbar\"", "\t{@render header?.()}\n\t<div\n\t\trole=\"toolbar\"")
ui_files[ui_path] = ui_text
ui_path = ROOT/"src/lib/components/location-chooser/LocationChange.svelte"
ui_text = ui_path.read_text()
ui_text = replace(ui_text, "let { class: className }: { class?: import(\"svelte/elements\").ClassValue } =", "let { class: className, wide = false }: { class?: import(\"svelte/elements\").ClassValue; wide?: boolean } =")
ui_text = replace(ui_text, "<div class=\"relative flex shrink-0\">", "<div class={[\"relative flex shrink-0\", wide && \"w-full\"]}>")
ui_text = replace(ui_text, "\"relative w-11 overflow-clip transition-none *:absolute *:top-1/2 *:left-1/2 *:flex *:-translate-1/2 *:items-center *:justify-center *:gap-1.5 active:translate-y-px\",", "wide ? \"h-11 w-full justify-start gap-3 rounded-full px-4 text-base\" : \"relative w-11 overflow-clip transition-none *:absolute *:top-1/2 *:left-1/2 *:flex *:-translate-1/2 *:items-center *:justify-center *:gap-1.5 active:translate-y-px\",")
ui_text = replace(ui_text, "{@attach chips?.chip(\"location\")}", "{@attach wide ? undefined : chips?.chip(\"location\")}")
ui_text = replace(ui_text, "\t\t<MapPinIcon weight=\"fill\" />", "\t\t<MapPinIcon weight=\"fill\" />\n\t\t{#if wide}<span>{autoUpdateLocation ? \"Current Location\" : \"Selected Location\"}</span>{/if}")
ui_files[ui_path] = ui_text
ui_path = ROOT/"src/routes/(protected)/(navbar)/(root)/top-bar/QuickFilters.svelte"
ui_text = ui_path.read_text()
ui_text = replace(ui_text, "\timport SlidersHorizontalIcon", "\timport StarIcon from \"phosphor-svelte/lib/StarIcon\";\n\timport SlidersHorizontalIcon")
ui_text = replace(ui_text, "active={sheetOnlyFiltersSent}", "active={sheetOnlyFiltersSent || gridState.customFiltering}")
ui_text = replace(ui_text, "<QuickFilterButton\n\tactive={ageEnabled}", "<QuickFilterToggle\n\tclass=\"rounded-full\"\n\taria-label={t(\"common.filters.favorites\")}\n\tbind:pressed={() => filters.isFavorite, (isFavorite) => gridState.filters.set({ isFavorite })}\n\t{@attach chips.chip(\"favorite\")}\n>\n\t<StarIcon weight=\"fill\" />\n</QuickFilterToggle>\n<QuickFilterButton\n\tactive={ageEnabled}")
ui_text = replace(ui_text, "<div class=\"flex h-9 w-fit items-center\">", "<div class=\"flex h-9 w-fit items-center gap-2 [&>[data-slot=toggle]]:rounded-full\">")
ui_files[ui_path] = ui_text
ui_path = ROOT/"src/lib/components/profile/ProfileMiniCard.svelte"
ui_text = ui_path.read_text()
ui_text = replace(ui_text, "\t\tanonymous = false,", "\t\tanonymous = false,\n\t\tflat = false,")
ui_text = replace(ui_text, "\t\tanonymous?: boolean;", "\t\tanonymous?: boolean;\n\t\tflat?: boolean;")
ui_text = replace(ui_text, "<div class=\"z-1 flex w-full items-center gap-0.5 p-0.5\">", "<div class={[\"z-1 flex w-full items-center gap-0.5\", flat ? \"bg-gradient-to-t from-black/75 to-transparent px-2 pt-6 pb-2\" : \"p-0.5\"]}>")
ui_text = replace(ui_text, "class=\"relative max-w-full min-w-0 shrink gap-0 overflow-visible media-pill\"", "class={[\"relative max-w-full min-w-0 shrink gap-0 overflow-visible\", flat ? \"h-auto border-0 bg-transparent p-0 text-sm font-normal text-white\" : \"media-pill\"]}")
ui_text = replace(ui_text, "\t\t\t\t<Frost\n\t\t\t\t\tsrc={photo}\n\t\t\t\t\tblur=\"pill\"\n\t\t\t\t\tclass=\"-inset-px\"\n\t\t\t\t\tphotoClass=\"-inset-s-0.5 -bottom-0.5\"\n\t\t\t\t/>", "\t\t\t\t{#if !flat}\n\t\t\t\t<Frost\n\t\t\t\t\tsrc={photo}\n\t\t\t\t\tblur=\"pill\"\n\t\t\t\t\tclass=\"-inset-px\"\n\t\t\t\t\tphotoClass=\"-inset-s-0.5 -bottom-0.5\"\n\t\t\t\t/>\n\t\t\t\t{/if}")
ui_text = replace(ui_text, "\"block shrink truncate font-semibold\",", "flat ? \"block shrink truncate font-normal text-white\" : \"block shrink truncate font-semibold\",")
ui_files[ui_path] = ui_text
ui_path = ROOT/"src/routes/(protected)/(navbar)/(root)/GridProfileMiniCard.svelte"
ui_text = ui_path.read_text()
ui_text = replace(ui_text, "class=\"overflow-hidden\" {...rest}", "class=\"overflow-hidden rounded-[4px]\" {...rest}")
ui_text = replace(ui_text, "\t<ProfileMiniCard\n", "\t<ProfileMiniCard\n\t\tflat\n")
ui_files[ui_path] = ui_text
ui_path = ROOT/"src/lib/components/shared/NavBar.svelte"
ui_text = ui_path.read_text()
ui_text = replace(ui_text, "\timport { tabsListVariants } from \"#lib/components/ui/tabs/index.ts\";\n", "")
ui_text = replace(ui_text, "bgClass=\"bg-linear-to-t from-background to-transparent\"", "bgClass=\"bg-background dark:bg-black\"")
ui_text = replace(ui_text, "class=\"flex justify-center gap-2 px-1\"", "class=\"mx-auto flex h-14 w-full max-w-160 items-center gap-0 px-2\"")
ui_text = replace(ui_text, "class={[\n\t\t\t\ttabsListVariants({ variant: \"default\" }),\n\t\t\t\t\"links min-w-0 [&>a>svg]:size-5!\",\n\t\t\t]}", "class=\"links flex h-full min-w-0 flex-1 items-stretch [&>a>svg]:size-6!\"")
ui_text = replace(ui_text, "\"flex size-14 shrink-0 rounded-full border bg-muted p-1 transition-colors motion-reduce:transition-none\",", "\"flex size-12 shrink-0 rounded-full p-1 transition-colors motion-reduce:transition-none\",")
ui_text = replace(ui_text, "\"border-2 border-accent\": currentTab === \"me\",\n\t\t\t\t\t\"border-border\": currentTab !== \"me\",", "\"ring-2 ring-foreground\": currentTab === \"me\",")
ui_text = replace(ui_text, "@apply relative inline-flex h-[calc(100%-1px)] max-w-max min-w-0 flex-1 flex-col items-center justify-center gap-0.5 rounded-full border border-transparent! px-3 py-1 text-xs whitespace-nowrap text-foreground/60 transition-colors group-data-vertical/tabs:rounded-2xl group-data-vertical/tabs:px-3 group-data-vertical/tabs:py-1.5 hover:bg-input/20 disabled:pointer-events-none disabled:opacity-50 motion-reduce:transition-none dark:text-muted-foreground dark:hover:bg-input/20 data-active:font-medium data-active:text-foreground dark:data-active:border-input dark:data-active:text-accent [&_svg]:pointer-events-none [&_svg]:shrink-0 [&_svg:not([class*='size-'])]:size-4;", "@apply relative inline-flex h-full min-w-0 flex-1 flex-col items-center justify-center gap-0.5 px-1 py-1 text-foreground/60 transition-colors hover:text-foreground data-active:text-foreground [&_svg]:pointer-events-none [&_svg]:shrink-0;")
ui_text = replace(ui_text, "@apply flex max-w-full flex-col items-center;", "@apply sr-only;")
ui_files[ui_path] = ui_text
ui_path = ROOT/"src/layout.css"
ui_text = ui_path.read_text()
ui_text = replace(ui_text, "@utility media-disc {", "[data-slot=\"grid-content\"] [data-slot=\"grid-cells\"] {\n\tgap: 1px;\n\tborder-radius: 0;\n\t--grid-radius-top: 4px;\n\t--grid-radius-bottom: 4px;\n}\n@utility media-disc {")
ui_files[ui_path] = ui_text
for path in (state.parent/'nearby.ts', state.parent/'nearby.check.ts'):
    if path.exists(): raise RuntimeError(f'File already exists: {path}')
s = replace(s, '\tsetNearbySort(enabled: boolean): void {', '''\tapplyNearbyOptions({ nearest, radius, unknown }: { nearest: boolean; radius: number | null; unknown: boolean }): void {
\t\tif (nearest === this.nearbySort && radius === this.maxDistance && unknown === this.includeUnknownDistance) return;
\t\tthis.maxDistance = radius;
\t\tthis.includeUnknownDistance = unknown;
\t\tthis.setNearbySort(nearest);
\t\tthis.scrollY = 0;
\t\tuntrack(() => { for (const listener of this.#startOverListeners) listener(); });
\t}

\tsetNearbySort(enabled: boolean): void {''')
for path, data in [(state,s),(grid,g), *ui_files.items()]: path.write_text(data)
# Stage exactly the reviewed UI paths for the existing CI commit.
subprocess.run(['git','-C',str(ROOT),'add','--', *[str(path.relative_to(ROOT)) for path in ui_files]], check=True)
for filename in ('nearby.ts','nearby.check.ts'):
    shutil.copyfile(HERE/filename, state.parent/filename)
print('Applied custom nearby grid to pinned source.')

# Received Albums: read existing chat history; always respect current access.
route = ROOT/"src/routes/(protected)/(navbar)/received-albums/+page.svelte"
if route.exists(): raise RuntimeError('Received albums route already exists')
route.parent.mkdir(parents=True, exist_ok=True)
route.write_text("<script lang=\"ts\">\n\timport { onDestroy } from \"svelte\";\n\timport { accountEpoch, isAccountEpochCurrent } from \"#lib/api/account-caches.ts\";\n\timport { getConversations } from \"#lib/api/messaging/conversations.ts\";\n\timport { getConversationMessages, getSingleMessage } from \"#lib/api/messaging/messages.ts\";\n\timport { forgetAlbumSlides, loadAlbumSlides, openAlbumLightbox } from \"#lib/components/album/album-lightbox.ts\";\n\timport { matureContentCovered } from \"#lib/components/mature-content/mature-content.ts\";\n\timport PageTitle from \"#lib/components/shared/PageTitle.svelte\";\n\timport type { ApiResponseMessage } from \"#lib/model/messaging/messages.ts\";\n\timport type { PageData } from \"./$types\";\n\n\tlet { data }: { data: PageData } = $props();\n\ttype AlbumMessage = Extract<ApiResponseMessage, {type: \"Album\" | \"ExpiringAlbum\" | \"ExpiringAlbumV2\"}>;\n\ttype Entry = { albumId: number; conversationId: string; messageId: string; sender: string; timestamp: number; status: \"available\" | \"unavailable\" | \"unknown\" };\n\ttype Chat = { id: string; name: string; cursor?: string; done: boolean };\n\tlet entries = $state<Entry[]>([]);\n\tlet chats = $state<Chat[]>([]);\n\tlet inboxPage = $state<number | null>(1);\n\tlet busy = $state(false);\n\tlet notice = $state(\"\");\n\tlet selected = $state(\"\");\n\tlet query = $state(\"\");\n\tlet availableOnly = $state(false);\n\tconst epoch = accountEpoch();\n\tlet destroyed = false;\n\tlet viewer: AbortController | null = null;\n\tconst active = () => !destroyed && isAccountEpochCurrent(epoch);\n\tonDestroy(() => { destroyed = true; viewer?.abort(); });\n\n\tfunction isAlbum(m: ApiResponseMessage): m is AlbumMessage {\n\t\treturn m.type === \"Album\" || m.type === \"ExpiringAlbum\" || m.type === \"ExpiringAlbumV2\";\n\t}\n\tfunction isAvailable(m: AlbumMessage): boolean {\n\t\tconst now = Date.now();\n\t\treturn !m.unsent && m.body.isViewable &&\n\t\t\t(m.body.expiresAt === null || m.body.expiresAt > now) &&\n\t\t\t(m.body.viewableUntil == null || m.body.viewableUntil > now);\n\t}\n\tfunction add(m: ApiResponseMessage, sender: string) {\n\t\tif (!isAlbum(m) || m.unsent || m.senderId === data.ourProfileId ||\n\t\t\tm.body.ownerProfileId === data.ourProfileId) return;\n\t\tconst entry: Entry = { albumId: m.body.albumId, conversationId: m.conversationId,\n\t\t\tmessageId: m.messageId, sender, timestamp: m.timestamp,\n\t\t\tstatus: isAvailable(m) ? \"available\" : \"unavailable\" };\n\t\tconst index = entries.findIndex(e => e.albumId === entry.albumId && e.conversationId === entry.conversationId);\n\t\tif (index === -1) entries = [...entries, entry];\n\t\telse if (entries[index]!.timestamp <= entry.timestamp) entries = entries.with(index, entry);\n\t}\n\tasync function scanChat(chat: Chat) {\n\t\tif (chat.done) return;\n\t\tconst result = await getConversationMessages({ conversationId: chat.id, ...(chat.cursor === undefined ? {} : {pageKey: chat.cursor}) });\n\t\tif (!active()) return;\n\t\tfor (const m of result.messages) add(m, result.profile.name || chat.name);\n\t\tconst cursor = result.messages.at(-1)?.messageId;\n\t\tconst index = chats.findIndex(c => c.id === chat.id);\n\t\tif (index !== -1) chats = chats.with(index, {...chat, cursor: cursor ?? chat.cursor, done: cursor === undefined || cursor === chat.cursor});\n\t}\n\tasync function scanNext() {\n\t\tif (busy) return;\n\t\tbusy = true; notice = \"\";\n\t\ttry {\n\t\t\tlet batch = chats.filter(c => c.cursor === undefined && !c.done).slice(0, 5);\n\t\t\tif (batch.length === 0 && inboxPage !== null) {\n\t\t\t\tconst page = inboxPage;\n\t\t\t\tconst response = await getConversations({ page });\n\t\t\t\tif (!active()) return;\n\t\t\t\tconst seen = new Set(chats.map(c => c.id));\n\t\t\t\tchats = [...chats, ...response.entries.filter(c => !seen.has(c.data.conversationId)).map(c => ({id: c.data.conversationId, name: c.data.name || \"Profile\", done:false}))];\n\t\t\t\tinboxPage = response.nextPage === page || !response.nextPage ? null : response.nextPage;\n\t\t\t\tbatch = chats.filter(c => c.cursor === undefined && !c.done).slice(0,5);\n\t\t\t}\n\t\t\tlet failed = 0;\n\t\t\tfor (const chat of batch) {\n\t\t\t\ttry { await scanChat(chat); } catch { failed++; }\n\t\t\t\tif (!active()) return;\n\t\t\t}\n\t\t\tnotice = failed ? \"Some chats could not be checked. Try again or select a chat.\" : \"Checked \" + batch.length + \" chats.\";\n\t\t} catch { if (active()) notice = \"Could not load chats. Try again.\"; }\n\t\tfinally { if (active()) busy = false; }\n\t}\n\tasync function older() {\n\t\tconst chat = chats.find(c => c.id === selected);\n\t\tif (!chat || chat.done || busy) return;\n\t\tbusy = true; notice = \"\";\n\t\ttry { await scanChat(chat); if (active()) notice = \"Checked another message page.\"; }\n\t\tcatch { if (active()) notice = \"Could not load older messages.\"; }\n\t\tfinally { if (active()) busy = false; }\n\t}\n\tfunction mark(entry: Entry, status: Entry[\"status\"]) {\n\t\tentries = entries.map(e => e.albumId === entry.albumId && e.conversationId === entry.conversationId ? {...e, status} : e);\n\t}\n\tasync function open(entry: Entry) {\n\t\tif (busy || viewer || !active()) return;\n\t\tif (matureContentCovered()) { notice = \"Media is hidden by your content visibility settings.\"; return; }\n\t\tbusy = true; notice = \"\";\n\t\ttry {\n\t\t\tconst { message } = await getSingleMessage({conversationId:entry.conversationId,messageId:entry.messageId});\n\t\t\tif (!active()) return;\n\t\t\tif (!isAlbum(message) || message.body.albumId !== entry.albumId || !isAvailable(message)) {\n\t\t\t\tmark(entry,\"unavailable\"); notice = \"This album is not currently available.\"; return;\n\t\t\t}\n\t\t\tforgetAlbumSlides(entry.albumId);\n\t\t\tconst slides = await loadAlbumSlides(entry.albumId);\n\t\t\tif (!active()) return;\n\t\t\tif (slides.length === 0) { mark(entry,\"unavailable\"); notice = \"No available album items.\"; return; }\n\t\t\tmark(entry,\"available\");\n\t\t\tconst controller = new AbortController(); viewer = controller;\n\t\t\tawait openAlbumLightbox({albumId:entry.albumId,slides,signal:controller.signal,onClosed:()=> { viewer = null; forgetAlbumSlides(entry.albumId); }});\n\t\t} catch { if (active()) { mark(entry,\"unknown\"); notice = \"Could not verify or open this album.\"; } }\n\t\tfinally { if (active()) busy = false; }\n\t}\n\tconst shown = $derived(entries.filter(e => (!availableOnly || e.status === \"available\") && e.sender.toLowerCase().includes(query.trim().toLowerCase())).toSorted((a,b)=>b.timestamp-a.timestamp));\n\tconst moreChats = $derived(inboxPage !== null || chats.some(c => c.cursor === undefined && !c.done));\n</script>\n\n<PageTitle page=\"Received albums\" />\n<main class=\"mx-auto flex w-full max-w-3xl flex-col gap-4 px-4 pt-3 pb-8\">\n\t<div class=\"flex items-center justify-between gap-2\">\n\t\t<h1 class=\"text-xl font-semibold\">Received albums</h1>\n\t\t<a href=\"/chat\" class=\"rounded-full bg-secondary px-4 py-2 text-sm\">Inbox</a>\n\t</div>\n\t<p class=\"text-sm text-muted-foreground\">Find album shares in your existing chats. Viewing always checks current access. No permanent media copies are saved.</p>\n\t<div class=\"flex flex-wrap items-center gap-2\">\n\t\t<button type=\"button\" class=\"rounded-full bg-primary px-4 py-2 text-primary-foreground disabled:opacity-50\" disabled={busy || !moreChats} onclick={() => void scanNext()}>{busy ? \"Checking…\" : \"Scan next 5 chats\"}</button>\n\t\t<input aria-label=\"Search by sender\" placeholder=\"Search by sender\" class=\"min-w-0 flex-1 rounded-full bg-secondary px-4 py-2\" bind:value={query} />\n\t</div>\n\t<label class=\"flex items-center gap-2 text-sm\"><input type=\"checkbox\" bind:checked={availableOnly} /> Available at last check</label>\n\t{#if chats.length}\n\t\t<div class=\"flex flex-wrap items-center gap-2\">\n\t\t\t<select aria-label=\"Chat for older messages\" class=\"min-w-0 flex-1 rounded-full bg-secondary px-3 py-2 text-sm\" bind:value={selected}>\n\t\t\t\t<option value=\"\">Choose chat for older messages</option>\n\t\t\t\t{#each chats as chat (chat.id)}<option value={chat.id}>{chat.name}{chat.done ? \" (end)\" : \"\"}</option>{/each}\n\t\t\t</select>\n\t\t\t<button type=\"button\" disabled={busy || !selected || chats.find(c=>c.id===selected)?.done} class=\"rounded-full bg-secondary px-3 py-2 text-sm disabled:opacity-50\" onclick={() => void older()}>Older messages</button>\n\t\t</div>\n\t{/if}\n\t<p role=\"status\" class=\"text-sm text-muted-foreground\">{notice || entries.length + \" album shares found\"}</p>\n\t{#if shown.length === 0}\n\t\t<p class=\"py-8 text-center text-muted-foreground\">No matching album shares yet.</p>\n\t{:else}\n\t\t{#each shown as entry (entry.conversationId + \":\" + entry.albumId)}\n\t\t\t<div class=\"flex flex-col gap-2 rounded-xl bg-secondary/50 p-3\">\n\t\t\t\t<div class=\"flex items-center justify-between gap-2\">\n\t\t\t\t\t<span class=\"min-w-0 truncate font-semibold\">{entry.sender}</span>\n\t\t\t\t\t<span class=\"text-xs text-muted-foreground\">{new Date(entry.timestamp).toLocaleDateString()}</span>\n\t\t\t\t</div>\n\t\t\t\t<p class=\"text-xs text-muted-foreground\">{entry.status === \"available\" ? \"Available at last check\" : entry.status === \"unavailable\" ? \"Not available at last check\" : \"Access not verified\"}</p>\n\t\t\t\t<div class=\"flex gap-2\">\n\t\t\t\t\t<button type=\"button\" disabled={busy} class=\"flex-1 rounded-full bg-primary px-3 py-2 text-sm text-primary-foreground disabled:opacity-50\" onclick={() => void open(entry)}>Check &amp; open</button>\n\t\t\t\t\t<a class=\"flex-1 rounded-full bg-secondary px-3 py-2 text-center text-sm\" href={\"/chat/\" + encodeURIComponent(entry.conversationId)}>Open chat</a>\n\t\t\t\t</div>\n\t\t\t</div>\n\t\t{/each}\n\t{/if}\n</main>\n")
header = ROOT/"src/routes/(protected)/(navbar)/(root)/top-bar/TopBar.svelte"
header.write_text(replace(header.read_text(), 'class="flex h-9 items-center justify-center"', 'class="flex h-9 items-center justify-between"'))
header.write_text(replace(header.read_text(), '</span>\n\t\t\t</div>\n\t\t\t<LocationChange wide />', '</span>\n\t\t\t\t<a href="/received-albums" class="rounded-full bg-secondary px-3 py-1.5 text-sm">Albums</a>\n\t\t\t</div>\n\t\t\t<LocationChange wide />'))
lightbox = ROOT/"src/lib/components/album/album-lightbox.ts"
lightbox.write_text(replace(lightbox.read_text(), 'const album = await getAlbumContent(albumId);', 'const album = await getAlbumContent(albumId);\n\tif (!album.albumViewable) throw new Error("Album is no longer available");'))
subprocess.run(['git','-C',str(ROOT),'add','--',str(route.relative_to(ROOT)),str(header.relative_to(ROOT)),str(lightbox.relative_to(ROOT))],check=True)
print('Added Received Albums gallery with access checks and chat links.')

# v2.1–v2.4 incremental improvements, pinned source only.
changed = []
p = ROOT/"src/lib/grid/smart-nearby.ts"
assert not p.exists(), str(p)
p.parent.mkdir(parents=True, exist_ok=True)
p.write_text("import { knownDistance, sortNearest, type NearbyProfile } from \"./nearby\";\nexport type NearbyMode = \"smart\" | \"nearest\" | \"standard\";\nexport function sortNearby<T extends NearbyProfile>(items: readonly T[], mode: NearbyMode): T[] {\n\tif (mode === \"standard\") return [...items];\n\tif (mode === \"nearest\") return sortNearest(items);\n\tconst known = sortNearest(items.filter(item => knownDistance(item) !== null));\n\tlet i = 0;\n\treturn items.map(item => knownDistance(item) === null ? item : known[i++]!);\n}\nexport function keepNearby<T extends NearbyProfile>(previous: readonly T[], refreshed: readonly T[], mode: NearbyMode): T[] {\n\tif (mode === \"standard\") return [...refreshed];\n\tconst byId = new Map(refreshed.map(item => [item.id,item]));\n\tconst result: T[] = [];\n\tfor (const old of previous) {\n\t\tconst current = byId.get(old.id);\n\t\tif (current !== undefined) { result.push(current); byId.delete(old.id); }\n\t}\n\treturn [...result,...sortNearby([...byId.values()],mode)];\n}\n")
changed.append(p)

p = ROOT/"src/lib/grid/smart-nearby.test.ts"
assert not p.exists(), str(p)
p.parent.mkdir(parents=True, exist_ok=True)
p.write_text("import { describe, expect, it } from \"vitest\";\nimport { sortNearby, keepNearby } from \"./smart-nearby\";\nimport type { NearbyProfile } from \"./nearby\";\nconst p = (id: number, distance: number | null): NearbyProfile => ({id, type:\"rendered\",distance});\nconst items = [p(1,500),p(2,null),p(3,10),{id:4,type:\"lazy\"} as NearbyProfile,p(5,0)];\nconst ids = (a: NearbyProfile[]) => a.map(x=>x.id);\ndescribe(\"smart nearby\",()=>{\n\tit(\"keeps unknown and lazy slots\",()=>expect(ids(sortNearby(items,\"smart\"))).toEqual([5,2,3,4,1]));\n\tit(\"preserves standard order\",()=>expect(ids(sortNearby(items,\"standard\"))).toEqual([1,2,3,4,5]));\n\tit(\"puts unknown last in nearest mode\",()=>expect(ids(sortNearby(items,\"nearest\"))).toEqual([5,3,1,2,4]));\n\tit(\"preserves existing entries during auto refresh\",()=>expect(ids(keepNearby([p(1,500)],[p(2,null),p(3,10),p(1,1)],\"smart\"))).toEqual([1,2,3]));\n});\n")
changed.append(p)

p = ROOT/"src/lib/chat/opened-albums.ts"
assert not p.exists(), str(p)
p.parent.mkdir(parents=True, exist_ok=True)
p.write_text("import z from \"zod\";\nimport { registerAccountCache } from \"#lib/api/account-caches.ts\";\nimport { signedInProfileIdSnapshot } from \"#lib/api/current-session.ts\";\n\nconst entrySchema = z.object({\n\talbumId: z.number().int().nonnegative(),\n\tconversationId: z.string().min(1).max(200),\n\tmessageId: z.string().min(1).max(200),\n\tsender: z.string().max(200),\n\ttimestamp: z.number().finite().nonnegative(),\n});\nexport type OpenedAlbum = z.infer<typeof entrySchema> & { status: \"available\" | \"unavailable\" | \"unknown\" };\nconst prefix = \"open-grind:album-history:v1:\";\nconst limit = 1000;\nfunction key() {\n\tconst id = signedInProfileIdSnapshot();\n\treturn id === null ? null : prefix + id;\n}\nfunction read(): z.infer<typeof entrySchema>[] {\n\ttry {\n\t\tconst k = key();\n\t\tif (k === null) return [];\n\t\tconst raw: unknown = JSON.parse(localStorage.getItem(k) ?? \"[]\");\n\t\tif (!Array.isArray(raw)) return [];\n\t\treturn raw.slice(-limit).flatMap(item => {\n\t\t\tconst parsed = entrySchema.safeParse(item);\n\t\t\treturn parsed.success ? [parsed.data] : [];\n\t\t});\n\t} catch { return []; }\n}\nfunction write(entries: z.infer<typeof entrySchema>[]): boolean {\n\ttry {\n\t\tconst k = key();\n\t\tif (k === null) return false;\n\t\tlocalStorage.setItem(k, JSON.stringify(entries.slice(-limit)));\n\t\treturn true;\n\t} catch { return false; }\n}\nexport function rememberOpenedAlbum(entry: OpenedAlbum): boolean {\n\tconst parsed = entrySchema.safeParse(entry);\n\tif (!parsed.success) return false;\n\tconst entries = read().filter(e => e.albumId !== entry.albumId || e.conversationId !== entry.conversationId);\n\treturn write([...entries, parsed.data]);\n}\nexport function openedAlbums(): OpenedAlbum[] {\n\treturn read().map(entry => ({ ...entry, status: \"unknown\" }));\n}\nexport function clearOpenedAlbums(): boolean {\n\ttry {\n\t\tconst k = key();\n\t\tif (k !== null) localStorage.removeItem(k);\n\t\treturn true;\n\t} catch { return false; }\n}\nregisterAccountCache({ reset: () => {\n\ttry {\n\t\tfor (const k of Object.keys(localStorage)) if (k.startsWith(prefix)) localStorage.removeItem(k);\n\t} catch { /* Storage unavailable. */ }\n}});\n")
changed.append(p)

p = ROOT/"src/routes/(protected)/(navbar)/message-search/+page.svelte"
assert not p.exists(), str(p)
p.parent.mkdir(parents=True, exist_ok=True)
p.write_text("<script lang=\"ts\">\n\timport { onDestroy } from \"svelte\";\n\timport { accountEpoch, isAccountEpochCurrent } from \"#lib/api/account-caches.ts\";\n\timport { getConversations } from \"#lib/api/messaging/conversations.ts\";\n\timport { getConversationMessages } from \"#lib/api/messaging/messages.ts\";\n\timport PageTitle from \"#lib/components/shared/PageTitle.svelte\";\n\ttype Chat = { id:string; name:string };\n\ttype Hit = { id:string; text:string; time:number };\n\tlet chats = $state<Chat[]>([]);\n\tlet hits = $state<Hit[]>([]);\n\tlet query = $state(\"\");\n\tlet activeQuery = $state(\"\");\n\tlet selected = $state(\"\");\n\tlet activeChat = $state(\"\");\n\tlet nextPage = $state<number|null>(1);\n\tlet cursor = $state<string|undefined>();\n\tlet ended = $state(false);\n\tlet busy = $state(false);\n\tlet status = $state(\"\");\n\tlet destroyed = false;\n\tconst epoch = accountEpoch();\n\tconst alive = () => !destroyed && isAccountEpochCurrent(epoch);\n\tonDestroy(()=>{destroyed=true;});\n\tasync function loadChats() {\n\t\tif (busy || nextPage === null) return;\n\t\tbusy = true; status=\"\";\n\t\ttry {\n\t\t\tconst response = await getConversations({page:nextPage});\n\t\t\tif (!alive()) return;\n\t\t\tconst existing = new Set(chats.map(c=>c.id));\n\t\t\tchats = [...chats,...response.entries.filter(c=>!existing.has(c.data.conversationId)).map(c=>({id:c.data.conversationId,name:c.data.name||\"Profile\"}))];\n\t\t\tnextPage = response.nextPage === nextPage ? null : response.nextPage;\n\t\t} catch { if (alive()) status=\"Could not load chats.\"; }\n\t\tfinally { if (alive()) busy=false; }\n\t}\n\tasync function search(more=false) {\n\t\tif (busy || !selected || !query.trim()) return;\n\t\tif (!more) { hits=[];cursor=undefined;ended=false;activeQuery=query.trim();activeChat=selected; }\n\t\tif (ended || selected!==activeChat || query.trim()!==activeQuery) return;\n\t\tbusy=true;status=\"\";\n\t\ttry {\n\t\t\tconst result=await getConversationMessages({conversationId:activeChat,...(cursor===undefined?{}:{pageKey:cursor})});\n\t\t\tif (!alive()) return;\n\t\t\tconst q=activeQuery.toLowerCase();\n\t\t\tconst existing=new Set(hits.map(h=>h.id));\n\t\t\tconst fresh:Hit[]=[];\n\t\t\tfor (const m of result.messages) {\n\t\t\t\tif (m.unsent || m.type!==\"Text\" || existing.has(m.messageId) || !m.body.text.toLowerCase().includes(q)) continue;\n\t\t\t\tfresh.push({id:m.messageId,text:m.body.text,time:m.timestamp});\n\t\t\t}\n\t\t\thits=[...hits,...fresh];\n\t\t\tconst next=result.messages.at(-1)?.messageId;\n\t\t\tended=next===undefined||next===cursor;cursor=next;\n\t\t\tstatus=hits.length+\" matches in scanned pages\";\n\t\t} catch { if (alive()) status=\"Could not search this page.\"; }\n\t\tfinally { if (alive()) busy=false; }\n\t}\n</script>\n<PageTitle page=\"Search messages\"/>\n<main class=\"mx-auto flex w-full max-w-3xl flex-col gap-3 px-4 pt-3 pb-nav-clear\">\n\t<div class=\"flex justify-between\"><h1 class=\"text-xl font-semibold\">Search messages</h1><a href=\"/chat\" class=\"rounded-full bg-secondary px-3 py-2 text-sm\">Inbox</a></div>\n\t<button type=\"button\" class=\"rounded-full bg-secondary px-3 py-2\" disabled={busy || nextPage===null} onclick={()=>void loadChats()}>Load more chats</button>\n\t<select aria-label=\"Chat\" class=\"rounded-lg bg-secondary p-3\" bind:value={selected} disabled={busy}><option value=\"\">Select a conversation</option>{#each chats as c (c.id)}<option value={c.id}>{c.name}</option>{/each}</select>\n\t<input aria-label=\"Search text\" class=\"rounded-lg bg-secondary p-3\" placeholder=\"Enter text\" bind:value={query} disabled={busy}/>\n\t<div class=\"flex gap-2\"><button type=\"button\" class=\"flex-1 rounded-full bg-primary p-2 text-primary-foreground\" disabled={busy||!selected||!query.trim()} onclick={()=>void search()}>Search</button><button type=\"button\" class=\"flex-1 rounded-full bg-secondary p-2\" disabled={busy||ended||selected!==activeChat||query.trim()!==activeQuery||!activeQuery} onclick={()=>void search(true)}>Older messages</button></div>\n\t<p role=\"status\" class=\"text-sm text-muted-foreground\">{status}</p>\n\t{#each hits as hit (hit.id)}<div class=\"rounded-xl bg-secondary/50 p-3\"><p class=\"break-words\">{hit.text}</p><p class=\"text-xs text-muted-foreground\">{new Date(hit.time).toLocaleString()}</p><a class=\"text-sm underline\" href={\"/chat/\"+encodeURIComponent(activeChat)}>Open chat</a></div>{/each}\n</main>\n")
changed.append(p)
p = ROOT/"src/lib/grid/grid-state.svelte.ts"
x = p.read_text()
x = replace(x, "import { filterNearby, preserveOrder, sortNearest } from \"./nearby.ts\";", "import { filterNearby } from \"./nearby.ts\";\nimport { keepNearby, sortNearby, type NearbyMode } from \"./smart-nearby\";")
x = replace(x, "nearbySort = $state(true);", "nearbySort = $state<NearbyMode>(\"smart\");")
x = replace(x, "{ nearest: boolean; radius: number | null; unknown: boolean }", "{ nearest: NearbyMode; radius: number | null; unknown: boolean }")
x = replace(x, "setNearbySort(enabled: boolean): void {\n\t\tif (this.nearbySort === enabled) return;\n\t\tthis.nearbySort = enabled;\n\t\tif (enabled) this.items = sortNearest(this.items);\n\t\telse this.retry();", "setNearbySort(enabled: NearbyMode): void {\n\t\tif (this.nearbySort === enabled) return;\n\t\tthis.nearbySort = enabled;\n\t\tthis.retry();")
x = replace(x, "this.nearbySort = true;", "this.nearbySort = \"smart\";")
x = replace(x, "(this.nearbySort ? sortNearest(newItems) : newItems)", "sortNearby(newItems, this.nearbySort)")
x = replace(x, "!this.nearbySort ? refreshedItems :\n\t\t\t\topts?.automatic && geohash === requestedGeohash\n\t\t\t\t\t? preserveOrder(this.items, refreshedItems)\n\t\t\t\t\t: sortNearest(refreshedItems);", "opts?.automatic && geohash === requestedGeohash\n\t\t\t\t\t? keepNearby(this.items, refreshedItems, this.nearbySort)\n\t\t\t\t\t: sortNearby(refreshedItems, this.nearbySort);")
p.write_text(x)
changed.append(p)

p = ROOT/"src/routes/(protected)/(navbar)/(root)/GridFilters.svelte"
x = p.read_text()
x = replace(x, "<option value={true}>Nearest first</option>\n\t\t\t\t<option value={false}>Standard</option>", "<option value={\"smart\"}>Smart Nearby</option>\n\t\t\t\t<option value={\"nearest\"}>Nearest first</option>\n\t\t\t\t<option value={\"standard\"}>Standard</option>")
x = replace(x, "Uses reported distances for loaded profiles only.", "Smart Nearby keeps unknown distances in their original positions. Only reported distances are sorted.")
x = replace(x, "\t\t\t<Button\n\t\t\t\ttype=\"submit\"", "\t\t\t<Button variant=\"outline\" onclick={() => { gridState.filters.resetFilters(); gridState.applyNearbyOptions({ nearest: \"smart\", radius: null, unknown: true }); open = false; }}>Reset all</Button>\n\t\t\t<Button\n\t\t\t\ttype=\"submit\"")
p.write_text(x)
changed.append(p)

p = ROOT/"src/routes/(protected)/chat/[conversationId]/message-composer/attachments/albums/album-share-actions.svelte.ts"
x = p.read_text()
x = replace(x, "import { SvelteSet } from \"svelte/reactivity\";", "import { SvelteSet } from \"svelte/reactivity\";\nimport type { AlbumExpirationType } from \"#lib/model/messaging/albums.ts\";")
x = replace(x, "\t\tshared,\n\t}: {", "\t\tshared,\n\t\texpirationType,\n\t}: {")
x = replace(x, "\t\tshared: boolean;\n\t}): Promise<void>", "\t\tshared: boolean;\n\t\texpirationType?: AlbumExpirationType;\n\t}): Promise<void>")
x = replace(x, "if (shared) await shareAlbum({ albumId, profileIds: [profileId] })", "if (shared) await shareAlbum({ albumId, profileIds: [profileId], ...(expirationType === undefined ? {} : { expirationType }) })")
p.write_text(x)
changed.append(p)

p = ROOT/"src/routes/(protected)/chat/[conversationId]/message-composer/attachments/albums/ComposerAlbumsTab.svelte"
x = p.read_text()
x = replace(x, "import type { MyAlbum }", "import type { AlbumExpirationType, MyAlbum }")
x = replace(x, "let pendingUnshares = $state(0);", "let pendingUnshares = $state(0);\n\tlet expirationType = $state<AlbumExpirationType>(\"INDEFINITE\");")
x = replace(x, ".update({ albumId, profileId, shared: true })", ".update({ albumId, profileId, shared: true, expirationType })")
x = replace(x, "<MediaGrid\n", "{#if mode === \"sharing\"}\n\t<label class=\"flex items-center justify-between gap-2 px-4 py-2 text-sm\">Album access duration\n\t\t<select class=\"rounded-full bg-secondary px-3 py-2\" bind:value={expirationType}>\n\t\t\t<option value=\"INDEFINITE\">Until revoked</option>\n\t\t\t<option value=\"ONCE\">One view</option>\n\t\t\t<option value=\"TEN_MINUTES\">10 minutes</option>\n\t\t\t<option value=\"ONE_HOUR\">1 hour</option>\n\t\t\t<option value=\"ONE_DAY\">24 hours</option>\n\t\t</select>\n\t</label>\n\t<p class=\"px-4 text-xs text-muted-foreground\">Timer availability depends on your account. If rejected, no album is shared.</p>\n{/if}\n<MediaGrid\n")
p.write_text(x)
changed.append(p)

p = ROOT/"src/lib/components/album/AlbumPreview.svelte"
x = p.read_text()
x = replace(x, "\t\tonexpired,\n", "\t\tonexpired,\n\t\tonopened,\n")
x = replace(x, "\t\tonexpired?: () => Promise<void>;", "\t\tonexpired?: () => Promise<void>;\n\t\tonopened?: () => void;")
x = replace(x, "if (controller.signal.aborted) return;\n\t\t\t\tpreview =\n", "if (controller.signal.aborted) return;\n\t\t\t\tif (slides.length > 0) onopened?.();\n\t\t\t\tpreview =\n")
p.write_text(x)
changed.append(p)

p = ROOT/"src/routes/(protected)/chat/[conversationId]/messages/message/AlbumMessage.svelte"
x = p.read_text()
x = replace(x, "import AlbumPreview from", "import { rememberOpenedAlbum } from \"#lib/chat/opened-albums.ts\";\n\timport { getConversationState } from \"../../conversation-state.svelte\";\n\timport type { ApiResponseMessage } from \"#lib/model/messaging/messages.ts\";\n\timport AlbumPreview from")
x = replace(x, "let { message }: { message: AlbumMessage[\"body\"] } = $props();", "let { message, original }: { message: AlbumMessage[\"body\"]; original?: ApiResponseMessage } = $props();\n\tconst conversationState = getConversationState();")
x = replace(x, "\t\tonexpired={renewMedia}", "\t\tonexpired={renewMedia}\n\t\tonopened={() => { if (original && !album.isOurAlbum && !original.unsent) rememberOpenedAlbum({ albumId: message.albumId, conversationId: original.conversationId, messageId: original.messageId, timestamp: original.timestamp, sender: conversationState().profile?.name || \"Profile\", status: \"unknown\" }); }}")
p.write_text(x)
changed.append(p)

p = ROOT/"src/routes/(protected)/chat/[conversationId]/messages/message/Message.svelte"
x = p.read_text()
x = replace(x, "<AlbumMessage message={message.body} />", "<AlbumMessage message={message.body} original={message} />")
p.write_text(x)
changed.append(p)

p = ROOT/"src/routes/(protected)/chat/[conversationId]/messages/message/album-message.svelte.ts"
x = p.read_text()
x = replace(x, "if (this.#peerProfileId === null) return viewable;", "if (!this.isOurAlbum || this.#peerProfileId === null) return viewable;")
p.write_text(x)
changed.append(p)

p = ROOT/"src/routes/(protected)/(navbar)/received-albums/+page.svelte"
x = p.read_text()
x = replace(x, "import { getConversations }", "import { clearOpenedAlbums, openedAlbums, rememberOpenedAlbum } from \"#lib/chat/opened-albums.ts\";\n\timport { getConversations }")
x = replace(x, "let entries = $state<Entry[]>([]);", "let entries = $state<Entry[]>(openedAlbums());")
x = replace(x, "mark(entry,\"available\");", "mark(entry,\"available\");\n\t\t\trememberOpenedAlbum(entry);")
x = replace(x, "No permanent media copies are saved.", "Opened album history stays on this device after restart. Media is temporary; access is checked before viewing.")
x = replace(x, "pb-8\">", "pb-nav-clear\">")
p.write_text(x)
changed.append(p)

p = ROOT/"src/routes/(protected)/chat/+layout@(protected).svelte"
x = p.read_text()
x = replace(x, "<ConversationsList {covered} filtersLocked={uncovering} />", "<div class=\"flex gap-2 px-4 pt-2 text-sm\"><a class=\"rounded-full bg-secondary px-3 py-2\" href=\"/received-albums\">Albums</a><a class=\"rounded-full bg-secondary px-3 py-2\" href=\"/message-search\">Search messages</a></div>\n\t\t\t\t\t<ConversationsList {covered} filtersLocked={uncovering} />")
p.write_text(x)
changed.append(p)

subprocess.run(['git','-C',str(ROOT),'add','--',*[str(p.relative_to(ROOT)) for p in changed]],check=True)
print('Added smart nearby, album history, timer selector and message search.')

# Compact Browse v2.5: respect system safe areas, hide full header on downward scroll.
changed = []
p = ROOT/"src/routes/(protected)/(navbar)/(root)/browse-chrome.ts"
assert not p.exists(), str(p)
p.write_text("export type BrowseChromeState = { top:number; direction:number; travel:number; collapsed:boolean };\nexport const initialBrowseChrome: BrowseChromeState = {top:0,direction:0,travel:0,collapsed:false};\nexport function nextChrome(prev: BrowseChromeState, rawTop: number, maxTop: number): BrowseChromeState {\n const top = Math.max(0, Math.min(rawTop, Math.max(0, maxTop)));\n if (top <= 8) return {top, direction:0, travel:0, collapsed:false};\n const delta = top - prev.top;\n if (delta === 0) return prev;\n const direction = Math.sign(delta);\n const travel = Math.min(200, (direction === prev.direction ? prev.travel : 0) + Math.abs(delta));\n let collapsed = prev.collapsed;\n if (direction > 0 && top >= 124 && travel >= 24) collapsed = true;\n if (direction < 0 && travel >= 16) collapsed = false;\n return {top,direction,travel,collapsed};\n}\n")
changed.append(p)

p = ROOT/"src/routes/(protected)/(navbar)/(root)/browse-chrome.test.ts"
assert not p.exists(), str(p)
p.write_text("import { describe, expect, it } from \"vitest\";\nimport { initialBrowseChrome, nextChrome } from \"./browse-chrome\";\ndescribe(\"compact browse chrome\", () => {\n\tit(\"initial small scroll stays visible\", () => {\n\t\tlet state = initialBrowseChrome;\n\t\tfor (const top of [10,35,60]) state = nextChrome(state, top, 500);\n\t\texpect(state.collapsed).toBe(false);\n\t});\n\tit(\"scroll down hides all filters\", () => {\n\t\tlet state = initialBrowseChrome;\n\t\tfor (const top of [20,80,124]) state = nextChrome(state, top, 500);\n\t\texpect(state.collapsed).toBe(true);\n\t});\n\tit(\"minor scroll jitter stays hidden\", () => {\n\t\tlet state = initialBrowseChrome;\n\t\tfor (const top of [140,136,140,135]) state = nextChrome(state, top, 500);\n\t\texpect(state.collapsed).toBe(true);\n\t});\n\tit(\"scroll up reopens\", () => {\n\t\tlet state = initialBrowseChrome;\n\t\tfor (const top of [150,145,132]) state = nextChrome(state, top, 500);\n\t\texpect(state.collapsed).toBe(false);\n\t});\n\tit(\"return to top resets\", () => {\n\t\tlet state = initialBrowseChrome;\n\t\tfor (const top of [150,0]) state = nextChrome(state, top, 500);\n\t\texpect(state.collapsed).toBe(false);\n\t});\n\tit(\"negative bounce stays visible\", () => {\n\t\tlet state = initialBrowseChrome;\n\t\tfor (const top of [-30,0]) state = nextChrome(state, top, 500);\n\t\texpect(state.collapsed).toBe(false);\n\t});\n\tit(\"bottom rubber band does not trigger upward reveal\", () => {\n\t\tlet state = initialBrowseChrome;\n\t\tfor (const top of [500,530,510]) state = nextChrome(state, top, 500);\n\t\texpect(state.collapsed).toBe(true);\n\t});\n\tit(\"reverse jitter does not collapse\", () => {\n\t\tlet state = initialBrowseChrome;\n\t\tfor (const top of [150,120,124,130]) state = nextChrome(state, top, 500);\n\t\texpect(state.collapsed).toBe(false);\n\t});\n});\n")
changed.append(p)
p = ROOT/"src/routes/(protected)/(navbar)/(root)/+page.svelte"
x = p.read_text()
x = replace(x, "import TopBar from \"./top-bar/TopBar.svelte\";", "import TopBar from \"./top-bar/TopBar.svelte\";\n\timport { initialBrowseChrome, nextChrome } from \"./browse-chrome\";")
x = replace(x, "let grid: ReturnType<typeof Grid> | undefined = $state();", "let grid: ReturnType<typeof Grid> | undefined = $state();\n\tlet headerCollapsed = $state(false);\n\tlet chrome = initialBrowseChrome;\n\tfunction handleScroll() {\n\t\tconst el = gridContainer;\n\t\tif (!el) return;\n\t\tgridState.scrollY = el.scrollTop;\n\t\tchrome = nextChrome(chrome, el.scrollTop, el.scrollHeight - el.clientHeight);\n\t\theaderCollapsed = chrome.collapsed;\n\t}\n\tfunction showHeader() {\n\t\tchrome = initialBrowseChrome;\n\t\theaderCollapsed = false;\n\t}")
x = replace(x, "if (gridContainer) gridContainer.scrollTop = 0;", "showHeader();\n\t\t\tif (gridContainer) gridContainer.scrollTop = 0;")
x = replace(x, "<TopBar />", "<TopBar collapsed={headerCollapsed} />")
x = replace(x, "class=\"pull-scroller scroll-pt-header-clear-40 scroll-pb-nav-clear\"", "class={[\"pull-scroller scroll-pb-nav-clear\", headerCollapsed ? \"scroll-pt-0\" : \"scroll-pt-header-clear-31\"]}")
x = replace(x, "onscroll={() =>\n\t\t\t\t\t(gridState.scrollY = gridContainer?.scrollTop ?? 0)}", "onscroll={handleScroll}")
x = replace(x, "gap-2 px-0 pt-header-clear-40 pb-nav-clear", "gap-1 px-0 pt-header-clear-31 pb-nav-clear")
x = replace(x, "<a href=\"/right-now\" class=\"absolute end-4 bottom-[calc(var(--nav-clear)+var(--safe-area-bottom)+1rem)] z-10 flex min-h-12 items-center rounded-full bg-secondary px-5 text-sm font-semibold text-secondary-foreground shadow-lg\">{t(\"shell.navBar.tabs.rightNow\")}</a>", "{#if !headerCollapsed}\n\t\t\t\t<a href=\"/right-now\" class=\"absolute end-3 bottom-nav-clear z-10 flex min-h-11 items-center rounded-full bg-secondary px-4 text-sm font-semibold text-secondary-foreground shadow-lg\">{t(\"shell.navBar.tabs.rightNow\")}</a>\n\t\t\t{/if}")
x = replace(x, "if (keyboardFocused) grid?.focusFirstCard();", "showHeader();\n\t\t\t\t\tif (keyboardFocused) grid?.focusFirstCard();")
p.write_text(x)
changed.append(p)

p = ROOT/"src/routes/(protected)/(navbar)/(root)/top-bar/TopBar.svelte"
x = p.read_text()
x = replace(x, "let openFilters = $state({ all: false, age: false, position: false });", "let { collapsed = false }: { collapsed?: boolean } = $props();\n\tlet openFilters = $state({ all: false, age: false, position: false });")
x = replace(x, "<QuickFiltersBar contentClass=\"gap-2 px-4\">", "<QuickFiltersBar compact collapsed={collapsed && !openFilters.all && !openFilters.age && !openFilters.position} contentClass=\"gap-1.5\">")
x = replace(x, "class=\"flex flex-col gap-2 px-4\"", "class=\"flex flex-col gap-1 px-2\"")
x = replace(x, "class=\"flex h-9 items-center justify-between\"", "class=\"flex h-9 items-center justify-between\"")
x = replace(x, "class=\"flex h-full items-center border-b-2 border-foreground px-2 text-lg font-semibold\"", "class=\"flex h-full items-center border-b-2 border-foreground px-1.5 text-base font-semibold\"")
x = replace(x, "class=\"rounded-full bg-secondary px-3 py-1.5 text-sm\"", "class=\"flex min-h-9 items-center rounded-full bg-secondary px-3 text-sm\"")
p.write_text(x)
changed.append(p)

p = ROOT/"src/lib/components/filters/QuickFiltersBar.svelte"
x = p.read_text()
x = replace(x, "<script lang=\"ts\">", "<script lang=\"ts\">\n\timport { tick } from \"svelte\";")
x = replace(x, "import { topChrome } from \"#lib/util/screen-chrome.svelte.ts\";", "import { remeasureScreenChrome, topChrome } from \"#lib/util/screen-chrome.svelte.ts\";")
x = replace(x, "\t\theader,\n\t\tchildren,", "\t\theader,\n\t\tcompact = false,\n\t\tcollapsed = false,\n\t\tchildren,")
x = replace(x, "\t\theader?: import(\"svelte\").Snippet;", "\t\theader?: import(\"svelte\").Snippet;\n\t\tcompact?: boolean;\n\t\tcollapsed?: boolean;")
x = replace(x, "const chips = setQuickFilterChips(new QuickFilterChips());", "const chips = setQuickFilterChips(new QuickFilterChips());\n\t$effect(() => {\n\t\tif (!compact) return;\n\t\t// Recalculate overlay clearance when the fixed header is hidden or restored.\n\t\tconst hidden = collapsed;\n\t\tvoid tick().then(() => { if (hidden === collapsed) remeasureScreenChrome(); });\n\t});")
x = replace(x, "class=\"fixed top-0 left-0 z-10 w-full px-safe\"", "class={[\"fixed top-0 left-0 z-10 w-full px-safe\", compact && \"transition-[transform,opacity,visibility] duration-200 ease-out motion-reduce:transition-none\", compact && collapsed && \"-translate-y-full opacity-0 invisible pointer-events-none\"]}\n\tinert={compact && collapsed}\n\taria-hidden={compact && collapsed ? true : undefined}\n\tontransitionend={() => { if (compact) remeasureScreenChrome(); }}")
x = replace(x, "contentClass=\"flex flex-col pt-fixed-header\"", "contentClass={[\"flex flex-col\", compact ? \"pt-[calc(var(--safe-area-top)+0.25rem)]\" : \"pt-fixed-header\"]}")
x = replace(x, "\"scrollbar-thin -mt-1 flex gap-0.5 overflow-x-auto p-4 pt-1\",", "\"scrollbar-thin flex gap-0.5 overflow-x-auto\",\n\t\t\tcompact ? \"px-2 py-1\" : \"-mt-1 p-4 pt-1\",")
p.write_text(x)
changed.append(p)

p = ROOT/"src/lib/components/location-chooser/LocationChange.svelte"
x = p.read_text()
x = replace(x, "wide ? \"h-11 w-full justify-start gap-3 rounded-full px-4 text-base\"", "wide ? \"h-9 w-full justify-start gap-2 rounded-full px-3 text-sm\"")
p.write_text(x)
changed.append(p)

p = ROOT/"src/lib/components/shared/NavBar.svelte"
x = p.read_text()
x = replace(x, "class=\"fixed bottom-0 z-50 w-full pt-2 px-safe pb-fixed-nav\"", "class=\"fixed bottom-0 z-50 w-full pt-1 px-safe pb-[var(--safe-area-bottom)]\"")
x = replace(x, "class=\"mx-auto flex h-14 w-full max-w-160 items-center gap-0 px-2\"", "class=\"mx-auto flex h-11 w-full max-w-160 items-center gap-0 px-1\"")
x = replace(x, "[&>a>svg]:size-6!", "[&>a>svg]:size-5!")
x = replace(x, "\"flex size-12 shrink-0 rounded-full p-1 transition-colors motion-reduce:transition-none\"", "\"flex size-11 shrink-0 rounded-full p-1 transition-colors motion-reduce:transition-none\"")
p.write_text(x)
changed.append(p)

p = ROOT/"src/layout.css"
x = p.read_text()
x = replace(x, "--nav-height: 4rem;", "--nav-height: 3rem;")
x = replace(x, "--grid-radius-top: 4px;", "--grid-radius-top: 2px;")
x = replace(x, "--grid-radius-bottom: 4px;", "--grid-radius-bottom: 2px;")
p.write_text(x)
changed.append(p)

p = ROOT/"src/routes/(protected)/(navbar)/(root)/GridProfileMiniCard.svelte"
x = p.read_text()
x = replace(x, "class=\"overflow-hidden rounded-[4px]\" {...rest}", "class=\"overflow-hidden rounded-[2px]\" {...rest}")
p.write_text(x)
changed.append(p)

subprocess.run(['git','-C',str(ROOT),'add','--',*[str(p.relative_to(ROOT)) for p in changed]],check=True)
print('Applied compact Browse and direction-aware header hiding.')

# Persist album index only; do not persist private media or signed URLs.
p = ROOT/"src/routes/(protected)/(navbar)/received-albums/+page.svelte"
x = p.read_text()
x = replace(x, "if (index === -1) entries = [...entries, entry];\n\t\telse if (entries[index]!.timestamp <= entry.timestamp) entries = entries.with(index, entry);", "if (index === -1) { entries = [...entries, entry]; rememberOpenedAlbum(entry); }\n\t\telse if (entries[index]!.timestamp <= entry.timestamp) { entries = entries.with(index, entry); rememberOpenedAlbum(entry); }")
x = replace(x, "<p role=\"status\" class=\"text-sm text-muted-foreground\">", "<div class=\"flex justify-end\"><button type=\"button\" class=\"text-xs text-muted-foreground underline\" disabled={busy} onclick={() => { if (clearOpenedAlbums()) { entries = []; chats = []; inboxPage = 1; selected = \"\"; notice = \"Album history cleared.\"; } else notice = \"Could not clear stored history.\"; }}>Clear history</button></div>\n\t<p role=\"status\" class=\"text-sm text-muted-foreground\">")
x = replace(x, "rememberOpenedAlbum(entry);\n\t\t\tconst controller", "if (!rememberOpenedAlbum(entry)) notice = \"History could not be saved to device storage.\";\n\t\t\tconst controller")
p.write_text(x)
subprocess.run(['git','-C',str(ROOT),'add','--',str(p.relative_to(ROOT))],check=True)

# Album access diagnostics and retry directly in conversation (no permission bypass).
changed = []
p = ROOT/"src/lib/chat/album-access.ts"
assert not p.exists(), str(p)
p.write_text("import { httpStatusOf } from \"#lib/api/api-error.ts\";\nimport { getSingleMessage } from \"#lib/api/messaging/messages.ts\";\nimport { accountEpoch, isAccountEpochCurrent } from \"#lib/api/account-caches.ts\";\nimport { forgetAlbumSlides, loadAlbumSlides, type AlbumSlide } from \"#lib/components/album/album-lightbox.ts\";\nimport type { ApiResponseMessage } from \"#lib/model/messaging/messages.ts\";\n\nexport class AlbumAccessError extends Error {\n\tconstructor(readonly reason: \"expired\" | \"removed\" | \"denied\" | \"empty\" | \"cancelled\", message: string) { super(message); }\n}\nexport function checkAlbumMessage(message: ApiResponseMessage, albumId: number, now = Date.now()): void {\n\tif (message.unsent || (message.type !== \"Album\" && message.type !== \"ExpiringAlbum\" && message.type !== \"ExpiringAlbumV2\") || message.body.albumId !== albumId)\n\t\tthrow new AlbumAccessError(\"removed\", \"The album message is no longer available.\");\n\tconst body = message.body;\n\tif ((body.expiresAt !== null && body.expiresAt <= now) || (body.viewableUntil != null && body.viewableUntil <= now))\n\t\tthrow new AlbumAccessError(\"expired\", \"The server-reported viewing period has ended.\");\n\tif (!body.isViewable)\n\t\tthrow new AlbumAccessError(\"denied\", \"The server currently marks this album unavailable. It does not specify whether the reason is the album limit or revoked access.\");\n}\nexport function describeAlbumAccessError(error: unknown): string {\n\tif (error instanceof AlbumAccessError) return error.message;\n\tconst status = httpStatusOf(error);\n\tif (status === 403) return \"Server denied access (403). Album limit or revoked access could not be distinguished.\";\n\tif (status === 404 || status === 410) return \"Album or message unavailable on server (\" + status + \").\";\n\tif (status === 429) return \"Too many requests. Try again later.\";\n\tif (status !== null) return \"Album check failed (HTTP \" + status + \").\";\n\tif (error instanceof Error && error.message === \"Album is no longer available\")\n\t\treturn \"Album content is marked unavailable by the server. Reason unspecified.\";\n\treturn \"Could not verify access. Check your connection and try again.\";\n}\nexport async function checkAndLoadAlbum({albumId, conversationId, messageId, signal}: {albumId:number; conversationId:string; messageId:string; signal?:AbortSignal}): Promise<AlbumSlide[]> {\n\tconst epoch = accountEpoch();\n\tconst ensureActive = () => {\n\t\tif (signal?.aborted || !isAccountEpochCurrent(epoch))\n\t\t\tthrow new AlbumAccessError(\"cancelled\", \"Album check cancelled.\");\n\t};\n\tensureActive();\n\tconst {message} = await getSingleMessage({conversationId,messageId});\n\tensureActive();\n\tcheckAlbumMessage(message, albumId);\n\tforgetAlbumSlides(albumId);\n\tconst slides = await loadAlbumSlides(albumId);\n\tensureActive();\n\tif (!slides.length) throw new AlbumAccessError(\"empty\",\"No available album items.\");\n\treturn slides;\n}\n")
changed.append(p)
p = ROOT/"src/routes/(protected)/chat/[conversationId]/messages/message/AlbumMessage.svelte"
x = p.read_text()
x = replace(x, "<script lang=\"ts\">", "<script lang=\"ts\">\n\timport { onDestroy } from \"svelte\";\n\timport { checkAndLoadAlbum, describeAlbumAccessError } from \"#lib/chat/album-access.ts\";\n\timport { forgetAlbumSlides, openAlbumLightbox } from \"#lib/components/album/album-lightbox.ts\";\n\timport { matureContentCovered } from \"#lib/components/mature-content/mature-content.ts\";")
x = replace(x, "const album = new AlbumMessageState({ message: () => message });", "const album = new AlbumMessageState({ message: () => message });\n\tlet checking = $state(false);\n\tlet accessNotice = $state(\"\");\n\tlet pending: AbortController | null = null;\n\tonDestroy(() => pending?.abort());\n\tasync function checkOpen() {\n\t\tif (checking || !original || media.clone || album.isOurAlbum) return;\n\t\tif (matureContentCovered()) { accessNotice = \"Media is hidden by your content visibility settings.\"; return; }\n\t\tconst controller = new AbortController();\n\t\tpending = controller;\n\t\tchecking = true; accessNotice = \"\";\n\t\tconst albumId = message.albumId;\n\t\ttry {\n\t\t\tconst slides = await checkAndLoadAlbum({albumId, conversationId: original.conversationId, messageId: original.messageId, signal:controller.signal});\n\t\t\tif (controller.signal.aborted) return;\n\t\t\trememberOpenedAlbum({albumId,conversationId:original.conversationId,messageId:original.messageId,timestamp:original.timestamp,sender:conversationState().profile?.name || \"Profile\",status:\"unknown\"});\n\t\t\tawait openAlbumLightbox({albumId,slides,signal:controller.signal,onClosed:()=>forgetAlbumSlides(albumId)});\n\t\t} catch (error) { if (!controller.signal.aborted) accessNotice = describeAlbumAccessError(error); }\n\t\tfinally { if (!controller.signal.aborted) { checking = false; pending = null; } }\n\t}")
x = replace(x, "<LockedMedia class={media.cornerClass} />", "<LockedMedia class={media.cornerClass} />\n\t\t{#if original && !media.clone && !album.isOurAlbum}\n\t\t\t<div class=\"absolute inset-x-1 bottom-1 z-2 flex flex-col gap-1 rounded-lg bg-background/95 p-1.5\">\n\t\t\t\t<button type=\"button\" class=\"min-h-10 rounded-lg bg-secondary px-2 text-xs font-medium disabled:opacity-50\" disabled={checking} onclick={(event) => { event.stopPropagation(); void checkOpen(); }}>{checking ? \"Checking…\" : \"Check & open album\"}</button>\n\t\t\t\t{#if accessNotice}<p role=\"status\" class=\"max-h-24 overflow-auto break-words text-xs\">{accessNotice}</p>{/if}\n\t\t\t</div>\n\t\t{/if}")
p.write_text(x)
changed.append(p)

p = ROOT/"src/routes/(protected)/(navbar)/received-albums/+page.svelte"
x = p.read_text()
x = replace(x, "import { getConversationMessages, getSingleMessage } from \"#lib/api/messaging/messages.ts\";", "import { getConversationMessages } from \"#lib/api/messaging/messages.ts\";\n\timport { AlbumAccessError, checkAndLoadAlbum, describeAlbumAccessError } from \"#lib/chat/album-access.ts\";")
x = replace(x, "import { forgetAlbumSlides, loadAlbumSlides, openAlbumLightbox }", "import { forgetAlbumSlides, openAlbumLightbox }")
x = replace(x, "const { message } = await getSingleMessage({conversationId:entry.conversationId,messageId:entry.messageId});\n\t\t\tif (!active()) return;\n\t\t\tif (!isAlbum(message) || message.body.albumId !== entry.albumId || !isAvailable(message)) {\n\t\t\t\tmark(entry,\"unavailable\"); notice = \"This album is not currently available.\"; return;\n\t\t\t}\n\t\t\tforgetAlbumSlides(entry.albumId);\n\t\t\tconst slides = await loadAlbumSlides(entry.albumId);", "const slides = await checkAndLoadAlbum({albumId:entry.albumId,conversationId:entry.conversationId,messageId:entry.messageId});")
x = replace(x, "catch { if (active()) { mark(entry,\"unknown\"); notice = \"Could not verify or open this album.\"; } }", "catch (error) { if (active()) { mark(entry,error instanceof AlbumAccessError && error.reason !== \"cancelled\" ? \"unavailable\" : \"unknown\"); notice = describeAlbumAccessError(error); } }")
p.write_text(x)
changed.append(p)

subprocess.run(['git','-C',str(ROOT),'add','--',*[str(p.relative_to(ROOT)) for p in changed]],check=True)

# Local own-album revocation timers and foreground message-only notices.
changed = []
p = ROOT/"src/lib/chat/own-album-timers.ts"
assert not p.exists(), str(p)
p.write_text("import z from \"zod\";\nimport { getAlbumShares, unshareAlbum } from \"#lib/api/messaging/albums.ts\";\nimport { signedInProfileIdSnapshot } from \"#lib/api/current-session.ts\";\nimport { accountEpoch, isAccountEpochCurrent } from \"#lib/api/account-caches.ts\";\nimport { albumShares } from \"#lib/chat/album-shares.svelte.ts\";\nimport { toast } from \"svelte-sonner\";\n\nconst schema = z.array(z.object({albumId:z.number().int().positive(),profileId:z.number().int().positive(),due:z.number().finite().positive(),token:z.string()}));\ntype Timer = z.infer<typeof schema>[number];\nexport type LocalAlbumDuration = \"INDEFINITE\" | \"TEN_MINUTES\" | \"ONE_HOUR\" | \"ONE_DAY\";\nconst durations = {INDEFINITE:0,TEN_MINUTES:600000,ONE_HOUR:3600000,ONE_DAY:86400000};\nfunction key(owner:number){return \"open-grind:own-album-timers:v1:\"+owner;}\nfunction read(owner:number):Timer[]{const raw=localStorage.getItem(key(owner)); return raw===null?[]:schema.parse(JSON.parse(raw));}\nfunction write(owner:number,rows:Timer[]){localStorage.setItem(key(owner),JSON.stringify(rows));}\nfunction owner(){const id=signedInProfileIdSnapshot();if(id===null)throw new Error(\"Sign in first.\");return id;}\nexport function ensureTimerStorage(){const id=owner();write(id,read(id));}\nexport function setOwnAlbumTimer(albumId:number,profileId:number,duration:LocalAlbumDuration){\n const id=owner(),rows=read(id).filter(r=>r.albumId!==albumId||r.profileId!==profileId);\n const ms=durations[duration];if(ms)rows.push({albumId,profileId,due:Date.now()+ms,token:crypto.randomUUID()});\n write(id,rows);\n}\nexport function cancelOwnAlbumTimer(albumId:number,profileId:number){setOwnAlbumTimer(albumId,profileId,\"INDEFINITE\");}\nlet running=false;\nasync function check(){\n if(running||document.visibilityState!==\"visible\"||!navigator.onLine)return;\n const id=signedInProfileIdSnapshot();if(id===null)return;\n const epoch=accountEpoch();running=true;\n const active=()=>isAccountEpochCurrent(epoch)&&signedInProfileIdSnapshot()===id&&document.visibilityState===\"visible\";\n try{\n  for(const row of read(id).filter(r=>r.due<=Date.now()).slice(0,10)){\n   if(!active())break;\n   try{\n    const current=()=>active()&&read(id).some(r=>r.token===row.token);\n    const shares=await getAlbumShares(row.albumId);\n    if(!current())continue;\n    if(shares.profileIds.includes(row.profileId)){\n      await unshareAlbum({albumId:row.albumId,profileIds:[row.profileId]});\n      if(!current())continue;\n      albumShares.set({albumId:row.albumId,profileId:row.profileId,shared:false});\n    }\n    write(id,read(id).filter(r=>r.token!==row.token));\n   }catch{ /* Leave pending and retry when active again. */ }\n  }\n }catch{ /* Never guess a timer from invalid storage. */ }\n finally{running=false;}\n}\nexport function startOwnAlbumTimers(){\n const tick=()=>void check();\n const interval=window.setInterval(tick,15000);\n document.addEventListener(\"visibilitychange\",tick);window.addEventListener(\"online\",tick);window.addEventListener(\"focus\",tick);\n tick();return()=>{window.clearInterval(interval);document.removeEventListener(\"visibilitychange\",tick);window.removeEventListener(\"online\",tick);window.removeEventListener(\"focus\",tick);};\n}\nexport function warnTimerNotSaved(){toast.error(\"Album shared, but local timer was not saved. Revoke manually.\");}\n")
changed.append(p)
p = ROOT/"src/lib/chat/message-notices.ts"
assert not p.exists(), str(p)
p.write_text("import { toast } from \"svelte-sonner\";\nimport { goto } from \"$app/navigation\";\nimport { signedInProfileIdSnapshot } from \"#lib/api/current-session.ts\";\nimport { chatV1MessageSentEventSchema, ws } from \"#lib/ws.svelte.ts\";\nexport function startMessageNotices(){\n let stopped=false;const seen=new Set<string>();\n const sub=ws.on(\"chat.v1.message_sent\",chatV1MessageSentEventSchema,event=>{\n  const m=event.payload,id=signedInProfileIdSnapshot();\n  if(stopped||id===null||m.senderId===id||m.unsent||document.visibilityState!==\"visible\"||seen.has(m.messageId))return;\n  seen.add(m.messageId);if(seen.size>300){const first=seen.values().next().value;if(first!==undefined)seen.delete(first);}\n  if(location.pathname===\"/chat/\"+encodeURIComponent(m.conversationId))return;\n  toast.info(\"New message\",{action:{label:\"Open\",onClick:()=>{void goto(\"/chat/\"+encodeURIComponent(m.conversationId));}}});\n });\n return()=>{stopped=true;void sub.then(stop=>stop()).catch(()=>{});};\n}\n")
changed.append(p)
p = ROOT/"src/routes/(protected)/chat/[conversationId]/message-composer/attachments/albums/album-share-actions.svelte.ts"
x = p.read_text()
x = replace(x, "import type { AlbumExpirationType } from \"#lib/model/messaging/albums.ts\";", "import { ensureTimerStorage, setOwnAlbumTimer, cancelOwnAlbumTimer, warnTimerNotSaved, type LocalAlbumDuration } from \"#lib/chat/own-album-timers.ts\";")
x = replace(x, "expirationType?: AlbumExpirationType;", "expirationType?: LocalAlbumDuration;")
x = replace(x, "const wasShared =", "if (shared && expirationType && expirationType !== \"INDEFINITE\") ensureTimerStorage();\n\t\tconst wasShared =")
x = replace(x, "if (shared) await shareAlbum({ albumId, profileIds: [profileId], ...(expirationType === undefined ? {} : { expirationType }) });\n\t\t\telse await unshareAlbum({ albumId, profileIds: [profileId] });", "if (shared) await shareAlbum({ albumId, profileIds: [profileId] });\n\t\t\telse await unshareAlbum({ albumId, profileIds: [profileId] });\n\t\t\ttry {\n\t\t\t\tif (shared) setOwnAlbumTimer(albumId,profileId,expirationType ?? \"INDEFINITE\");\n\t\t\t\telse cancelOwnAlbumTimer(albumId,profileId);\n\t\t\t} catch { if (shared && expirationType && expirationType !== \"INDEFINITE\") warnTimerNotSaved(); }")
p.write_text(x)
changed.append(p)

p = ROOT/"src/routes/(protected)/chat/[conversationId]/message-composer/attachments/albums/ComposerAlbumsTab.svelte"
x = p.read_text()
x = replace(x, "import type { AlbumExpirationType, MyAlbum } from \"#lib/model/messaging/albums.ts\";", "import type { MyAlbum } from \"#lib/model/messaging/albums.ts\";\n\timport type { LocalAlbumDuration } from \"#lib/chat/own-album-timers.ts\";")
x = replace(x, "$state<AlbumExpirationType>(\"INDEFINITE\")", "$state<LocalAlbumDuration>(\"INDEFINITE\")")
x = replace(x, "\t\t\t<option value=\"ONCE\">One view</option>\n", "")
x = replace(x, "Timer availability depends on your account. If rejected, no album is shared.", "Local timer: access is revoked while the app is open and online, or on the next launch. Not a guaranteed server expiry.")
p.write_text(x)
changed.append(p)

p = ROOT/"src/routes/(protected)/+layout.svelte"
x = p.read_text()
x = replace(x, "import { onMount } from \"svelte\";", "import { onMount } from \"svelte\";\n\timport { startOwnAlbumTimers } from \"#lib/chat/own-album-timers.ts\";\n\timport { startMessageNotices } from \"#lib/chat/message-notices.ts\";")
x = replace(x, "$effect(() => startOnlineHeartbeat());", "$effect(() => startOnlineHeartbeat());\n\tonMount(startOwnAlbumTimers);\n\tonMount(startMessageNotices);")
p.write_text(x)
changed.append(p)

subprocess.run(['git','-C',str(ROOT),'add','--',*[str(p.relative_to(ROOT)) for p in changed]],check=True)

# History of explicitly opened visitor profiles; no hidden-identity recovery or automatic event collection.
changed = []
p = ROOT/"src/routes/(protected)/(navbar)/interest/views/opened-visitor-history.ts"
assert not p.exists(), str(p)
p.write_text("import z from \"zod\";\nimport { registerAccountCache } from \"#lib/api/account-caches.ts\";\nimport { signedInProfileIdSnapshot } from \"#lib/api/current-session.ts\";\nimport { isProfileViewable, onProfileViewabilityChange } from \"#lib/api/users/profile-viewability.ts\";\n\nconst prefix = \"open-grind:opened-view-profiles:v1:\";\nconst maxEntries = 100;\nconst maxAge = 30 * 86400000;\nconst schema = z.array(z.object({profileId:z.number().int().positive(),openedAt:z.number().finite().nonnegative()}));\nexport type HistoryEntry = z.infer<typeof schema>[number];\nfunction key(){const account = signedInProfileIdSnapshot();return account===null?null:prefix+account;}\nexport function normalizeViewHistory(rows:HistoryEntry[],now:number):HistoryEntry[]{\n const unique=new Map<number,HistoryEntry>();\n for(const row of rows){\n  if(row.openedAt>now||now-row.openedAt>maxAge)continue;\n  const previous=unique.get(row.profileId);\n  if(!previous||previous.openedAt<row.openedAt)unique.set(row.profileId,row);\n }\n return [...unique.values()].sort((a,b)=>b.openedAt-a.openedAt).slice(0,maxEntries);\n}\nfunction read():HistoryEntry[]{\n try{const k=key();if(k===null)return [];const parsed=schema.safeParse(JSON.parse(localStorage.getItem(k)??\"[]\"));return parsed.success?normalizeViewHistory(parsed.data,Date.now()):[];}catch{return [];}\n}\nfunction write(rows:HistoryEntry[]):boolean{\n try{const k=key();if(k===null)return false;localStorage.setItem(k,JSON.stringify(normalizeViewHistory(rows,Date.now())));return true;}catch{return false;}\n}\nexport function rememberOpenedVisitor(profileId:number){\n if(!Number.isSafeInteger(profileId)||profileId<=0||profileId===signedInProfileIdSnapshot()||!isProfileViewable(profileId))return false;\n return write([...read(),{profileId,openedAt:Date.now()}]);\n}\nexport function openedVisitorHistory(){return read().filter(row=>isProfileViewable(row.profileId));}\nexport function removeOpenedVisitor(profileId:number){return write(read().filter(row=>row.profileId!==profileId));}\nexport function clearOpenedVisitorHistory(){return write([]);}\nonProfileViewabilityChange(({profileId,viewable})=>{if(!viewable)removeOpenedVisitor(profileId);});\nregisterAccountCache({reset:()=>{try{for(const k of Object.keys(localStorage))if(k.startsWith(prefix))localStorage.removeItem(k);}catch{}}});\n")
changed.append(p)
p = ROOT/"src/routes/(protected)/(navbar)/interest/views/OpenedVisitorHistory.svelte"
assert not p.exists(), str(p)
p.write_text("<script lang=\"ts\">\n import { onDestroy } from \"svelte\";\n import { goto } from \"$app/navigation\";\n import { accountEpoch,isAccountEpochCurrent } from \"#lib/api/account-caches.ts\";\n import { getBlockedUsers } from \"#lib/api/browse/blocks.ts\";\n import { getHiddenUsers } from \"#lib/api/browse/hides.ts\";\n import { refreshProfile,isUnviewableProfileError } from \"#lib/api/users/profiles.ts\";\n import { isProfileViewable,onProfileViewabilityChange } from \"#lib/api/users/profile-viewability.ts\";\n import { clearOpenedVisitorHistory,openedVisitorHistory,removeOpenedVisitor } from \"./opened-visitor-history.ts\";\n import type { ViewerProfile } from \"#lib/model/interest/views.ts\";\n import ProfileMiniCard from \"#lib/components/profile/ProfileMiniCard.svelte\";\n let { current }: {current:ViewerProfile[]} = $props();\n let entries=$state(openedVisitorHistory());\n let busy=$state<number|null>(null),notice=$state(\"\");\n const epoch=accountEpoch();let destroyed=false;\n const stop=onProfileViewabilityChange(()=>{entries=openedVisitorHistory();});\n onDestroy(()=>{destroyed=true;stop();});\n async function openProfile(id:number){\n  if(busy!==null)return;\n  busy=id;notice=\"\";\n  try{\n   const [blocks,hides]=await Promise.all([getBlockedUsers(),getHiddenUsers()]);\n   if(destroyed||!isAccountEpochCurrent(epoch))return;\n   if(!isProfileViewable(id)||blocks.some(p=>p.profileId===id)||hides.some(p=>p.profileId===id)){\n    removeOpenedVisitor(id);entries=openedVisitorHistory();notice=\"This profile is no longer available.\";return;\n   }\n   const profile=await refreshProfile(id);\n   if(destroyed||!isAccountEpochCurrent(epoch))return;\n   if(profile.profileId!==id||!isProfileViewable(id)){notice=\"This profile is no longer available.\";return;}\n   await goto(\"/profile/\"+id);\n  }catch(error){\n   if(destroyed||!isAccountEpochCurrent(epoch))return;\n   if(isUnviewableProfileError(error)){removeOpenedVisitor(id);entries=openedVisitorHistory();notice=\"This profile is no longer available.\";}\n   else notice=\"Could not verify profile access. Try again.\";\n  }finally{if(!destroyed)busy=null;}\n }\n function clearHistory(){if(clearOpenedVisitorHistory()){entries=[];notice=\"History cleared.\";}else notice=\"Could not clear history.\";}\n function remove(id:number){if(removeOpenedVisitor(id))entries=openedVisitorHistory();else notice=\"Could not remove entry.\";}\n</script>\n<div class=\"flex flex-col gap-2\">\n <div class=\"flex items-center justify-between gap-2\">\n  <p class=\"text-xs text-muted-foreground\">Profiles you selected in Views · up to 100, last 30 days.</p>\n  <button type=\"button\" class=\"shrink-0 text-xs underline\" onclick={clearHistory} disabled={busy!==null||!entries.length}>Clear</button>\n </div>\n {#if notice}<p role=\"status\" class=\"text-sm\">{notice}</p>{/if}\n <div class=\"grid grid-cols-3 gap-1\">\n {#each entries as entry (entry.profileId)}\n  {@const view=current.find(p=>p.profileId===entry.profileId)}\n  <div class=\"min-w-0 overflow-hidden rounded-sm border border-border/50\">\n   {#if view}\n    <ProfileMiniCard mediaHash={view.profileImageMediaHash} displayName={view.displayName} distance={view.distance} onlineUntil={view.onlineUntil} isFavorite={view.isFavorite} />\n   {:else}\n    <div class=\"flex aspect-square items-center justify-center bg-muted p-2 text-center text-xs text-muted-foreground\">Saved profile</div>\n   {/if}\n   <p class=\"truncate px-1 pt-1 text-[10px] text-muted-foreground\">{new Date(entry.openedAt).toLocaleString()}</p>\n   <button type=\"button\" class=\"w-full min-h-10 text-xs font-medium\" disabled={busy!==null} onclick={()=>void openProfile(entry.profileId)}>{busy===entry.profileId?\"Checking…\":\"Open profile\"}</button>\n   <button type=\"button\" class=\"w-full py-1 text-xs text-muted-foreground\" disabled={busy!==null} onclick={()=>remove(entry.profileId)}>Remove</button>\n  </div>\n {:else}\n  <p class=\"col-span-3 py-6 text-center text-sm text-muted-foreground\">Open a visible visitor profile in Recent to add it here.</p>\n {/each}\n </div>\n</div>\n")
changed.append(p)
p = ROOT/"src/routes/(protected)/(navbar)/interest/views/ViewedProfile.svelte"
x = p.read_text()
x = replace(x, "import ProfileMiniCard from \"#lib/components/profile/ProfileMiniCard.svelte\";", "import ProfileMiniCard from \"#lib/components/profile/ProfileMiniCard.svelte\";\n\timport { isPlainClick } from \"#lib/util/plain-click.ts\";\n\timport { rememberOpenedVisitor } from \"./opened-visitor-history.ts\";")
x = replace(x, "href=\"/profile/{view.profileId}\"", "href=\"/profile/{view.profileId}\"\n\t\tonclick={(event) => { if (isPlainClick(event)) rememberOpenedVisitor(view.profileId); }}")
p.write_text(x)
changed.append(p)
p = ROOT/"src/routes/(protected)/(navbar)/interest/views/ViewsGrid.svelte"
x = p.read_text()
x = replace(x, "import ViewedProfile from \"./ViewedProfile.svelte\";", "import ViewedProfile from \"./ViewedProfile.svelte\";\n\timport OpenedVisitorHistory from \"./OpenedVisitorHistory.svelte\";")
x = replace(x, "let columns = $state(lastColumns);", "let columns = $state(lastColumns);\n\tlet historyShowing = $state(false);\n\tconst currentProfiles = $derived(views.views.flatMap(entry => entry.type === \"profile\" ? [entry.profile] : []));")
x = replace(x, "{#if views.loading}", "<div class=\"flex gap-1 rounded-lg bg-secondary p-1\" aria-label=\"Views mode\">\n\t\t\t\t<button type=\"button\" aria-pressed={!historyShowing} class={[\"flex-1 rounded-md py-2 text-sm\", !historyShowing && \"bg-background font-semibold\"]} onclick={() => {historyShowing=false;}}>Recent</button>\n\t\t\t\t<button type=\"button\" aria-pressed={historyShowing} class={[\"flex-1 rounded-md py-2 text-sm\", historyShowing && \"bg-background font-semibold\"]} onclick={() => {historyShowing=true;}}>History</button>\n\t\t\t</div>\n\t\t\t{#if historyShowing}\n\t\t\t\t<OpenedVisitorHistory current={currentProfiles} />\n\t\t\t{:else if views.loading}")
p.write_text(x)
changed.append(p)

subprocess.run(['git','-C',str(ROOT),'add','--',*[str(p.relative_to(ROOT)) for p in changed]],check=True)

# Remove the unused manual import feature and require fresh access on received album openings.
changed = []
p = ROOT/"src/lib/components/album/AlbumPreview.svelte"
x = p.read_text()
x = replace(x, "\t\ttype AlbumSlide,\n\t\tloadAlbumSlides,", "\t\ttype AlbumSlide,\n\t\tforgetAlbumSlides,\n\t\tloadAlbumSlides,")
x = replace(x, "\t\tonopened,\n", "\t\tonopened,\n\t\tloadAuthorizedSlides,\n")
x = replace(x, "\t\tonopened?: () => void;", "\t\tonopened?: () => void;\n\t\tloadAuthorizedSlides?: (signal: AbortSignal) => Promise<AlbumSlide[]>;")
x = replace(x, "\t\tloadAlbumSlides(albumId)\n", "\t\t// Received media must never reuse the previous opening's permissions.\n\t\tif (!ourAlbum) forgetAlbumSlides(albumId);\n\t\tconst loading = loadAuthorizedSlides ? loadAuthorizedSlides(controller.signal) : loadAlbumSlides(albumId);\n\t\tloading\n")
x = replace(x, "\t\t\tonClosed: () => (preview = { status: \"idle\" }),", "\t\t\tonClosed: () => { if (!ourAlbum) forgetAlbumSlides(albumId); preview = { status: \"idle\" }; },")
p.write_text(x)
changed.append(p)
p = ROOT/"src/routes/(protected)/chat/[conversationId]/messages/message/AlbumMessage.svelte"
x = p.read_text()
x = replace(x, "\t\tonexpired={renewMedia}", "\t\tonexpired={renewMedia}\n\t\tloadAuthorizedSlides={original && !album.isOurAlbum && !media.clone ? (signal) => checkAndLoadAlbum({albumId: message.albumId, conversationId: original!.conversationId, messageId: original!.messageId, signal}) : undefined}")
p.write_text(x)
changed.append(p)

subprocess.run(['git','-C',str(ROOT),'add','--',*[str(p.relative_to(ROOT)) for p in changed]],check=True)

# v20: encrypted disk cache for server-verified own album media only (iOS).
changed = []
p = ROOT/"src-tauri/src/media/own_album_disk.rs"
assert not p.exists(), str(p)
p.write_text("//! Encrypted iOS cache for the signed-in user's own unlimited album content.\nuse std::{fs, io::{self, Write}, path::{Path, PathBuf}, sync::{Mutex, atomic::{AtomicU64, Ordering}}, time::SystemTime};\nuse std::os::unix::fs::OpenOptionsExt;\nuse boring2::symm::{Cipher, encrypt_aead, decrypt_aead};\nuse serde::{Deserialize, Serialize};\nuse sha2::{Digest, Sha256};\nuse tauri::{AppHandle, Manager, Runtime, http::{Response, StatusCode}};\nuse grindr::{GrindrClient, MediaFetcher};\nuse crate::state::AppState;\nuse super::{cache::CachedMedia, range::deliver_ranged, response::{Freshness, refused}, upstream};\n\nconst BUDGET: u64 = 500_000_000;\nconst KEY_NAME: &str = \"own-album-cache-key-v1\";\nconst MAX_FILE: u64 = super::MAX_MEDIA_BYTES as u64 + 4096;\nstatic LOCK: Mutex<()> = Mutex::new(());\nstatic EPOCH: AtomicU64 = AtomicU64::new(0);\n#[derive(Serialize, Deserialize)]\nstruct Payload { mime: String, #[serde(with = \"serde_bytes\")] data: Vec<u8> }\n\nfn root<R: Runtime>(app: &AppHandle<R>) -> Option<PathBuf> {\n    Some(app.path().app_local_data_dir().ok()?.join(\"own-album-cache-v1\"))\n}\nfn key() -> Option<[u8;32]> {\n    let entry = crate::storage::entry(KEY_NAME).ok()?;\n    match entry.get_secret() {\n        Ok(secret) => secret.as_slice().try_into().ok(),\n        Err(keyring_core::Error::NoEntry) => {\n            let mut key = [0;32];\n            getrandom::fill(&mut key).ok()?;\n            entry.set_secret(&key).ok()?;\n            Some(key)\n        }\n        Err(_) => None,\n    }\n}\nfn seal(key: &[u8;32], aad: &[u8], payload: &Payload) -> Option<Vec<u8>> {\n    let bytes = rmp_serde::to_vec_named(payload).ok()?;\n    let mut nonce = [0;12]; let mut tag = [0;16];\n    getrandom::fill(&mut nonce).ok()?;\n    let cipher = encrypt_aead(Cipher::aes_256_gcm(), key, Some(&nonce), aad, &bytes, &mut tag).ok()?;\n    Some([&nonce[..], &tag[..], &cipher[..]].concat())\n}\nfn open(key: &[u8;32], aad: &[u8], bytes: &[u8]) -> Option<Payload> {\n    if bytes.len() < 28 { return None; }\n    let data = decrypt_aead(Cipher::aes_256_gcm(), key, Some(&bytes[..12]), aad, &bytes[28..], &bytes[12..28]).ok()?;\n    rmp_serde::from_slice(&data).ok()\n}\nfn session(client: &GrindrClient) -> Option<(u64,String)> {\n    let rx = client.session_receiver(); let current = rx.borrow();\n    let s = current.as_ref()?;\n    let id = s.credentials.profile_id.as_ref()?.parse::<u64>().ok()?;\n    if id == 0 { return None; }\n    Some((id, s.token.as_ref()?.session_id.clone()))\n}\n#[derive(Deserialize)]\n#[serde(rename_all = \"camelCase\")]\nstruct Album { album_id:u64, profile_id:u64, album_viewable:bool, updated_at:String, content:Vec<Item> }\n#[derive(Deserialize)]\n#[serde(rename_all = \"camelCase\")]\nstruct Item { content_id:u64, url:String, processing:bool, remaining_views:Option<i64> }\nfn eligible(a:&Album, account:u64, album:u64, item:u64) -> Option<&Item> {\n    if a.album_id != album || a.profile_id != account || !a.album_viewable { return None; }\n    a.content.iter().find(|i| i.content_id == item && !i.processing && i.remaining_views.is_none() && i.url.starts_with(\"https://\"))\n}\nfn location(root:&Path, account:u64, album:u64, item:u64, version:&str, url:&str) -> (PathBuf,String) {\n    let source = url.split('?').next().unwrap_or(url);\n    let aad = format!(\"{account}:{album}:{item}:{version}:{source}\");\n    let name = format!(\"{:x}\", Sha256::digest(aad.as_bytes()));\n    (root.join(format!(\"{account}-{album}\")).join(name), aad)\n}\nfn mime_ok(s:&str) -> bool {\n    matches!(s,\"image/jpeg\"|\"image/png\"|\"image/webp\"|\"image/gif\"|\"video/mp4\"|\"video/quicktime\")\n}\nfn groups(root:&Path) -> io::Result<Vec<(PathBuf,u64,SystemTime)>> {\n    let mut groups = Vec::new();\n    match fs::read_dir(root) {\n        Err(e) if e.kind()==io::ErrorKind::NotFound => return Ok(groups),\n        Err(e) => return Err(e),\n        Ok(dir) => for g in dir {\n            let g=g?; if !g.file_type()?.is_dir() {continue;}\n            let mut size=0u64; let mut newest=SystemTime::UNIX_EPOCH;\n            for f in fs::read_dir(g.path())? {\n                let f=f?; if !f.file_type()?.is_file() {continue;}\n                let m=f.metadata()?; size=size.saturating_add(m.len());\n                newest=newest.max(m.modified().unwrap_or(SystemTime::UNIX_EPOCH));\n            }\n            groups.push((g.path(),size,newest));\n        }\n    }\n    groups.sort_by_key(|g|g.2);\n    Ok(groups)\n}\nfn read_file(path:&Path,aad:&str,epoch:u64) -> Option<Payload> {\n    let _guard=LOCK.lock().ok()?;\n    if EPOCH.load(Ordering::Acquire)!=epoch || fs::metadata(path).ok()?.len()>MAX_FILE {return None;}\n    let p=open(&key()?,aad.as_bytes(),&fs::read(path).ok()?)?;\n    if !mime_ok(&p.mime) || p.data.is_empty() || p.data.len()>super::MAX_MEDIA_BYTES {return None;}\n    Some(p)\n}\nfn put_file(root:&Path,path:&Path,aad:&str,epoch:u64,p:&Payload) -> Option<()> {\n    let _guard=LOCK.lock().ok()?;\n    if EPOCH.load(Ordering::Acquire)!=epoch || p.data.len()>super::MAX_MEDIA_BYTES || !mime_ok(&p.mime) {return None;}\n    let sealed=seal(&key()?,aad.as_bytes(),p)?;\n    let bytes=sealed.len() as u64; if bytes>MAX_FILE {return None;}\n    let group=path.parent()?;\n    let gs=groups(root).ok()?;\n    let mut total:u64=gs.iter().map(|g|g.1).sum();\n    if let Ok(m)=fs::metadata(path) {fs::remove_file(path).ok()?;total=total.saturating_sub(m.len());}\n    for (old,size,_) in gs {\n        if total.saturating_add(bytes)<=BUDGET {break;}\n        if old==group {continue;}\n        fs::remove_dir_all(old).ok()?;total=total.saturating_sub(size);\n    }\n    if total.saturating_add(bytes)>BUDGET {\n        if group.exists(){fs::remove_dir_all(group).ok()?;}\n        total=groups(root).ok()?.iter().map(|g|g.1).sum();\n        if total.saturating_add(bytes)>BUDGET {return None;}\n    }\n    fs::create_dir_all(group).ok()?;\n    let temp=group.join(format!(\"{}.tmp\",uuid::Uuid::new_v4()));\n    let result=fs::OpenOptions::new().write(true).create_new(true).mode(0o600).open(&temp)\n        .and_then(|mut f|f.write_all(&sealed)).and_then(|_|fs::rename(&temp,path));\n    if result.is_err(){let _=fs::remove_file(temp);}\n    result.ok()\n}\npub(crate) fn invalidate() {\n    if let Ok(_guard)=LOCK.lock(){\n        EPOCH.fetch_add(1,Ordering::AcqRel);\n        if let Ok(e)=crate::storage::entry(KEY_NAME){let _=e.delete_credential();}\n    }\n}\nfn purge(root:&Path,account:u64,album:u64,epoch:u64){\n    if let Ok(_guard)=LOCK.lock(){if EPOCH.load(Ordering::Acquire)==epoch{let _=fs::remove_dir_all(root.join(format!(\"{account}-{album}\")));}}\n}\nfn clear_root(root:&Path)->Result<(),String>{\n    let _guard=LOCK.lock().map_err(|_|\"Cache lock unavailable\".to_string())?;\n    EPOCH.fetch_add(1,Ordering::AcqRel);\n    if let Ok(e)=crate::storage::entry(KEY_NAME){let _=e.delete_credential();}\n    match fs::remove_dir_all(root){Ok(())=>Ok(()),Err(e) if e.kind()==io::ErrorKind::NotFound=>Ok(()),Err(e)=>Err(e.to_string())}\n}\npub(crate) fn clear_after_sign_out<R:Runtime>(app:&AppHandle<R>){if let Some(root)=root(app){let _=clear_root(&root);}}\n#[tauri::command]\npub async fn own_album_cache_size(app:AppHandle)->Result<u64,String>{\n    let root=root(&app).ok_or(\"Cache path unavailable\")?;\n    tauri::async_runtime::spawn_blocking(move||{\n        let _guard=LOCK.lock().map_err(|_|\"Cache lock unavailable\".to_string())?;\n        Ok(groups(&root).map_err(|e|e.to_string())?.iter().map(|g|g.1).sum::<u64>())\n    }).await.map_err(|e|e.to_string())?\n}\n#[tauri::command]\npub async fn clear_own_album_cache(app:AppHandle)->Result<(),String>{\n    let root=root(&app).ok_or(\"Cache path unavailable\")?;\n    tauri::async_runtime::spawn_blocking(move||clear_root(&root)).await.map_err(|e|e.to_string())?\n}\npub(super) async fn serve<R:Runtime>(app:&AppHandle<R>,path:&str,range:Option<&str>,is_head:bool)->Response<Vec<u8>>{\n    let Some((album,item))=path.strip_prefix(\"/a\").and_then(|s|s.split_once('-')) else{return refused(StatusCode::BAD_REQUEST);};\n    let (Ok(album_id),Ok(content_id))=(album.parse::<u64>(),item.parse::<u64>()) else{return refused(StatusCode::BAD_REQUEST);};\n    if album_id==0||content_id==0{return refused(StatusCode::BAD_REQUEST);}\n    let Ok(client)=app.state::<AppState>().client().cloned() else{return refused(StatusCode::SERVICE_UNAVAILABLE);};\n    let Some(account)=session(&client) else{return refused(StatusCode::UNAUTHORIZED);};\n    let epoch=EPOCH.load(Ordering::Acquire);\n    let active=||session(&client).as_ref()==Some(&account)&&EPOCH.load(Ordering::Acquire)==epoch;\n    let Ok(method)=crate::api::rest::parse_method(\"GET\") else{return refused(StatusCode::BAD_REQUEST);};\n    let Ok(raw)=client.request(method,&format!(\"/v2/albums/{album_id}\")).send().await else{return refused(StatusCode::BAD_GATEWAY);};\n    let disk=root(app);\n    if !active(){return refused(StatusCode::UNAUTHORIZED);}\n    if !(200..300).contains(&raw.status){\n        if matches!(raw.status,403|404|410){if let Some(root)=&disk{purge(root,account.0,album_id,epoch);}}\n        return refused(StatusCode::from_u16(raw.status).unwrap_or(StatusCode::BAD_GATEWAY));\n    }\n    let Ok(album)=serde_json::from_slice::<Album>(&raw.body) else{return refused(StatusCode::BAD_GATEWAY);};\n    let Some(item)=eligible(&album,account.0,album_id,content_id) else{\n        if let Some(root)=&disk{purge(root,account.0,album_id,epoch);}\n        return refused(StatusCode::FORBIDDEN);\n    };\n    let url=item.url.clone();\n    let loc=disk.as_ref().map(|r|location(r,account.0,album_id,content_id,&album.updated_at,&url));\n    if let Some((path,aad))=loc.clone(){\n        if let Ok(Some(hit))=tauri::async_runtime::spawn_blocking(move||read_file(&path,&aad,epoch)).await{\n            if !active(){return refused(StatusCode::UNAUTHORIZED);}\n            return deliver_ranged(&CachedMedia{content_type:Some(hit.mime),body:grindr::Bytes::from(hit.data)},range,is_head,Freshness::Uncacheable);\n        }\n    }\n    let fetcher=if url.split('?').next().unwrap_or(&url).to_ascii_lowercase().ends_with(\".mp4\"){MediaFetcher::MediaPlayer}else{MediaFetcher::ImageLoader};\n    let fetched=match upstream::fetch(app,&url,fetcher,None).await{\n        Ok(r)=>r,\n        Err(upstream::FetchError::Oversized)=>{\n            if !active(){return refused(StatusCode::UNAUTHORIZED);}\n            let response=upstream::serve_windowed(app,&url,fetcher,range,is_head).await;\n            if !active(){return refused(StatusCode::UNAUTHORIZED);}\n            return response;\n        }\n        Err(e)=>return upstream::refusal(e,&url),\n    };\n    if !active(){return refused(StatusCode::UNAUTHORIZED);}\n    if fetched.status!=200{return upstream::deliver_upstream(fetched,is_head);}\n    let media=CachedMedia{content_type:fetched.content_type,body:fetched.body};\n    if !is_head{\n        if let (Some(root),Some((path,aad)),Some(mime))=(disk,loc,media.content_type.clone()){\n            if mime_ok(&mime){\n                let p=Payload{mime,data:media.body.to_vec()};\n                let _=tauri::async_runtime::spawn_blocking(move||put_file(&root,&path,&aad,epoch,&p)).await;\n            }\n        }\n    }\n    if !active(){return refused(StatusCode::UNAUTHORIZED);}\n    deliver_ranged(&media,range,is_head,Freshness::Uncacheable)\n}\n#[cfg(test)]\nmod tests{\n    use super::*;\n    #[test] fn owner_only(){\n        let mut a=Album{album_id:7,profile_id:42,album_viewable:true,updated_at:\"v\".into(),content:vec![Item{content_id:8,url:\"https://example.test/a\".into(),processing:false,remaining_views:None}]};\n        assert!(eligible(&a,42,7,8).is_some());\n        assert!(eligible(&a,43,7,8).is_none());\n        a.content[0].remaining_views=Some(1); assert!(eligible(&a,42,7,8).is_none());\n        a.content[0].remaining_views=None;a.album_viewable=false;assert!(eligible(&a,42,7,8).is_none());\n    }\n    #[test] fn encrypted_and_bound(){\n        let p=Payload{mime:\"image/png\".into(),data:vec![1,2,3]};let key=[7;32];\n        let mut encrypted=seal(&key,b\"42:7:8\",&p).unwrap();\n        assert_eq!(open(&key,b\"42:7:8\",&encrypted).unwrap().data,p.data);\n        assert!(open(&key,b\"43:7:8\",&encrypted).is_none());\n        encrypted[0]^=1;assert!(open(&key,b\"42:7:8\",&encrypted).is_none());\n    }\n}\n")
changed.append(p)
p = ROOT/"src/lib/components/album/OwnAlbumDiskCache.svelte"
assert not p.exists(), str(p)
p.write_text("<script lang=\"ts\">\n    import { invoke } from \"@tauri-apps/api/core\";\n    import { onMount } from \"svelte\";\n    import { currentPlatform } from \"#lib/platform/os.ts\";\n    let bytes = $state<number | null>(null);\n    let busy = $state(false);\n    let notice = $state(\"\");\n    const enabled = !__DEMO__ && currentPlatform() === \"ios\";\n    async function refresh() {\n        if (!enabled) return;\n        try { bytes = await invoke<number>(\"own_album_cache_size\"); }\n        catch { notice = \"Cache size unavailable.\"; }\n    }\n    async function clear() {\n        if (busy) return;\n        busy = true; notice = \"\";\n        try { await invoke(\"clear_own_album_cache\"); await refresh(); }\n        catch { notice = \"Could not clear cache.\"; }\n        finally { busy = false; }\n    }\n    onMount(() => { void refresh(); });\n</script>\n{#if enabled}\n    <section class=\"mx-3 my-2 rounded-xl border p-3 text-sm\">\n        <div class=\"flex items-center justify-between gap-2\">\n            <div>\n                <p class=\"font-semibold\">Own album disk cache</p>\n                <p class=\"text-xs text-muted-foreground\">{bytes === null ? \"—\" : (bytes / 1_000_000).toFixed(1) + \" MB\"} / 500 MB</p>\n            </div>\n            <button type=\"button\" class=\"rounded-lg bg-secondary px-3 py-2\" disabled={busy} onclick={() => void clear()}>Clear</button>\n        </div>\n        <p class=\"mt-2 text-xs text-muted-foreground\">Encrypted; only your own eligible album files. Online verification required. Received albums are not stored here.</p>\n        {#if notice}<p role=\"status\" class=\"text-xs\">{notice}</p>{/if}\n    </section>\n{/if}\n")
changed.append(p)
p = ROOT/"src-tauri/src/media/mod.rs"
x = p.read_text()
x = replace(x, "mod cache;", "mod cache;\n#[cfg(target_os = \"ios\")]\npub(crate) mod own_album_disk;")
x = replace(x, "\t\tserve(app, decode_target(request.uri().path()), range, is_head).await", "\t\t#[cfg(target_os = \"ios\")]\n\t\tif request.uri().path().starts_with(\"/a\") {\n\t\t\tlet mut response = own_album_disk::serve(app, request.uri().path(), range.as_deref(), is_head).await;\n\t\t\tresponse.headers_mut().insert(header::CONTENT_SECURITY_POLICY, HeaderValue::from_static(\"sandbox\"));\n\t\t\treturn response;\n\t\t}\n\t\tserve(app, decode_target(request.uri().path()), range, is_head).await")
p.write_text(x)
changed.append(p)
p = ROOT/"src-tauri/src/lib.rs"
x = p.read_text()
x = replace(x, "            media::media_failure,", "            media::media_failure,\n            #[cfg(target_os = \"ios\")]\n            media::own_album_disk::own_album_cache_size,\n            #[cfg(target_os = \"ios\")]\n            media::own_album_disk::clear_own_album_cache,")
p.write_text(x)
changed.append(p)
p = ROOT/"src-tauri/src/api/auth.rs"
x = p.read_text()
x = replace(x, "\tforget_account(client, media).await?;", "\tforget_account(client, media).await?;\n\t#[cfg(target_os = \"ios\")]\n\tcrate::media::own_album_disk::clear_after_sign_out(app);")
x = replace(x, "\tAuthStorage::delete_credentials();\n\tSigningKeyStorage::delete();\n\tmedia.forget_everything().await;", "\tAuthStorage::delete_credentials();\n\tSigningKeyStorage::delete();\n\t#[cfg(target_os = \"ios\")]\n\tcrate::media::own_album_disk::invalidate();\n\tmedia.forget_everything().await;")
p.write_text(x)
changed.append(p)
p = ROOT/"src-tauri/src/storage/mod.rs"
x = p.read_text()
x = replace(x, "const ACCOUNTS: [&str; 4] = [", "const ACCOUNTS: [&str; 5] = [")
x = replace(x, "\tSTARTUP_PROBE,\n];", "\tSTARTUP_PROBE,\n\t\"own-album-cache-key-v1\",\n];")
p.write_text(x)
changed.append(p)
p = ROOT/"src/lib/components/album/album-lightbox.ts"
x = p.read_text()
x = replace(x, "import { mount } from \"svelte\";", "import { mount } from \"svelte\";\nimport { convertFileSrc } from \"@tauri-apps/api/core\";\nimport { currentPlatform } from \"#lib/platform/os.ts\";\nimport { signedInProfileIdSnapshot } from \"#lib/api/current-session.ts\";")
x = replace(x, "const album = await getAlbumContent(albumId);\n\tif (!album.albumViewable) throw new Error(\"Album is no longer available\");", "const album = await getAlbumContent(albumId);\n\tif (!album.albumViewable) throw new Error(\"Album is no longer available\");\n\tconst ownDiskEligible = !__DEMO__ && currentPlatform() === \"ios\" && album.profileId === signedInProfileIdSnapshot();")
x = replace(x, "const url = proxyMediaUrl(slide.url, { as: kind });", "const url = ownDiskEligible && slide.remainingViews === undefined && slide.url.startsWith(\"https://\")\n\t\t\t\t? convertFileSrc(`a${albumId}-${slide.contentId}`, \"ogmedia\")\n\t\t\t\t: proxyMediaUrl(slide.url, { as: kind });")
p.write_text(x)
changed.append(p)
p = ROOT/"src/routes/(protected)/(navbar)/settings/(subpage)/albums/+page.svelte"
x = p.read_text()
x = replace(x, "\timport AlbumTile from \"#lib/components/album/AlbumTile.svelte\";", "\timport AlbumTile from \"#lib/components/album/AlbumTile.svelte\";\n\timport OwnAlbumDiskCache from \"#lib/components/album/OwnAlbumDiskCache.svelte\";")
x = replace(x, "<MediaGrid\n", "<OwnAlbumDiskCache />\n<MediaGrid\n")
p.write_text(x)
changed.append(p)

subprocess.run(['git','-C',str(ROOT),'add','--',*[str(p.relative_to(ROOT)) for p in changed]],check=True)
