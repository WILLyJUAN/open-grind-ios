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
