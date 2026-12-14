"""Post-patch the pinned Open Grind UI after custom/apply.py's compact layout."""
from argparse import ArgumentParser
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent


def apply(root: Path, *, stage: bool = True, check: bool = False) -> None:
    root = root.resolve()
    routes = Path("src/routes/(protected)")
    browse = routes / "(navbar)/(root)"
    chat = routes / "chat"
    shared = Path("src/lib/components/shared")
    files: dict[Path, str] = {}

    def read(path: Path) -> str:
        return (root / path).read_text(encoding="utf-8")

    def edit(path: Path, before: str, after: str) -> None:
        text = files[path] if path in files else read(path)
        if text.count(after) == 1 and (before not in text or (before in after and text.count(before) == 1)):
            files[path] = text
            return
        if text.count(before) != 1:
            raise RuntimeError(f"{path}: expected a single anchor: {before[:90]!r}")
        files[path] = text.replace(before, after, 1)

    # Remove the visible title and shortcut, not PageTitle or the tab's a11y label.
    top = browse / "top-bar/TopBar.svelte"
    edit(top, '\timport { t } from "#lib/i18n/index.ts";\n\timport GridFilters',
         '\timport GridFilters')  # GridFilters only; no translated title in this component
    edit(top, '''\t\t<div class="flex flex-col gap-1 px-2">
\t\t\t<div class="flex h-9 items-center justify-between">
\t\t\t\t<span class="flex h-full items-center border-b-2 border-foreground px-1.5 text-base font-semibold">{t("shell.navBar.tabs.browse")}</span>
\t\t\t\t<a href="/received-albums" class="flex min-h-9 items-center rounded-full bg-secondary px-3 text-sm">Albums</a>
\t\t\t</div>
\t\t\t<LocationChange wide />
\t\t</div>''', '''\t\t<div class="px-2">
\t\t\t<LocationChange wide />
\t\t</div>''')

    edit(top, 'import CommandCenterTrigger from', '''import ClockCounterClockwiseIcon from "phosphor-svelte/lib/ClockCounterClockwiseIcon";
	import { onMount } from "svelte";
	import { signedInProfileIdSnapshot } from "#lib/api/current-session.ts";
	import { getViewsState } from "../../interest/views/views-state.svelte";
	import CommandCenterTrigger from''')
    edit(top, 'let openFilters = $state', '''onMount(() => {
		const account = signedInProfileIdSnapshot();
		if (account !== null) getViewsState(account).load();
	});
	let openFilters = $state''')
    edit(top, '''<div class="px-2">
			<LocationChange wide />
		</div>''', '''<div class="flex items-center gap-2 px-2">
			<div class="min-w-0 flex-1"><LocationChange wide /></div>
			<a class="relative flex size-9 shrink-0 items-center justify-center rounded-full bg-secondary before:absolute before:-inset-1" href="/visitor-history" aria-label="Visitor history" title="Visitor history">
				<ClockCounterClockwiseIcon size={21} />
			</a>
		</div>''')

    # A 36px row + 4px row gap disappeared. Preserve the safe-area offset
    # and the same grid gap for both normal layout and keyboard scrolling.
    grid = browse / "+page.svelte"
    edit(grid, '"scroll-pt-header-clear-31"', '"scroll-pt-header-clear-21"')
    edit(grid, ' px-0 pt-header-clear-31 pb-nav-clear',
         ' px-0 pt-header-clear-21 pb-nav-clear')
    edit(browse / "browse-chrome.ts", "top >= 124 && travel >= 24",
         "top >= 84 && travel >= 24")
    edit(grid, '<ScrollToTopButton\n\t\t\t\tcontainer={gridContainer}',
         '<ScrollToTopButton\n\t\t\t\treselectPath="/"\n\t\t\t\tcontainer={gridContainer}')

    # Inbox-only links in both phone and split layouts. Keep the filter bar
    # and the scrolling list inside their original pane, including on iPad.
    layout = chat / "+layout@(protected).svelte"
    old_links = '<div class="flex gap-2 px-4 pt-2 text-sm"><a class="rounded-full bg-secondary px-3 py-2" href="/received-albums">Albums</a><a class="rounded-full bg-secondary px-3 py-2" href="/message-search">Search messages</a></div>'
    edit(layout, '\t\t\t\t\t' + old_links + '\n\t\t\t\t\t<ConversationsList {covered} filtersLocked={uncovering} />',
         '\t\t\t\t\t<ConversationsList {covered} filtersLocked={uncovering} />')
    inbox = chat / "ConversationsList.svelte"
    edit(inbox, '''<div class="flex h-full w-full min-w-list-rail flex-col">
\t<div class="relative flex min-h-0 flex-1 flex-col">''',
         '''<div class="flex h-full w-full min-w-list-rail flex-col">
\t<div
\t\tclass="scrollbar-thin flex shrink-0 gap-2 overflow-x-auto px-4 pt-2 text-sm"
\t\tdata-scroll-intent="x"
\t\tinert={selecting || filtersLocked}
\t>
\t\t<a class="flex min-h-11 shrink-0 items-center rounded-full bg-secondary px-3" href="/received-albums">
\t\t\t{t("chat.composer.attachments.tabs.albums")}
\t\t</a>
\t\t<a class="flex min-h-11 shrink-0 items-center rounded-full bg-secondary px-3" href="/message-search">
\t\t\tSearch messages
\t\t</a>
\t</div>
\t<div class="relative flex min-h-0 flex-1 flex-col">''')
    edit(inbox, '<ScrollToTopButton\n\t\t\t{container}',
         '<ScrollToTopButton\n\t\t\treselectPath="/chat"\n\t\t\t{container}')

    # Do not intercept other tabs, modifier clicks, switching screens or
    # returning from a conversation. The app retains its existing history.
    bar = shared / "NavBar.svelte"
    edit(bar, '\timport { bottomChrome } from "#lib/util/screen-chrome.svelte.ts";',
         '\timport { bottomChrome } from "#lib/util/screen-chrome.svelte.ts";\n\timport { reselectTab } from "#lib/util/tab-reselect.ts";')
    edit(bar, 'if (!isPlainClick(event)) return;',
         'if (event.defaultPrevented || !isPlainClick(event)) return;')
    edit(bar, '''if (current === landsOn) {
\t\t\t\tevent.preventDefault();
\t\t\t\treturn;''', '''if (current === landsOn) {
\t\t\t\tevent.preventDefault();
\t\t\t\treselectTab(current);
\t\t\t\treturn;''')

    # Use the existing gesture-aware, reduced-motion-aware glide. Trigger its
    # normal onjump hook without moving keyboard focus away from the tab.
    button = shared / "ScrollToTopButton.svelte"
    edit(button, '\timport { cn } from "#lib/util/utils.ts";',
         '\timport { onTabReselect, type ScrollTab } from "#lib/util/tab-reselect.ts";\n\timport { cn } from "#lib/util/utils.ts";')
    edit(button, '\t\tcontainer,\n\t\ttext,', '\t\tcontainer,\n\t\treselectPath,\n\t\ttext,')
    edit(button, 'container: HTMLElement | null;\n\t\ttext?: string;',
         'container: HTMLElement | null;\n\t\treselectPath?: ScrollTab;\n\t\ttext?: string;')
    edit(button, '''\t\treturn () => {
\t\t\tel.removeEventListener("scroll", onScroll);''',
         '''\t\tconst stopReselect = reselectPath
\t\t\t? onTabReselect(reselectPath, () => {
\t\t\t\t\tif (!el.isConnected || el.closest("[inert], [data-leaving], [data-covered]")) return;
\t\t\t\t\tjump(false);
\t\t\t\t})
\t\t\t: undefined;
\t\treturn () => {
\t\t\tstopReselect?.();
\t\t\tel.removeEventListener("scroll", onScroll);''')
    edit(button, '''\tfunction scrollToTop() {
\t\tconst el = container;
\t\tif (!el) return;
\t\tconst keyboardFocused =
\t\t\tdocument.activeElement?.matches(":focus-visible") ?? false;
\t\tatTop = true;''',
         '''\tfunction scrollToTop() {
\t\tjump(document.activeElement?.matches(":focus-visible") ?? false);
\t}

\tfunction jump(keyboardFocused: boolean) {
\t\tconst el = container;
\t\tif (!el) return;
\t\tatTop = true;''')

    for name in ("tab-reselect.ts", "tab-reselect.test.ts"):
        files[Path("src/lib/util") / name] = (HERE / name).read_text(encoding="utf-8")
    files[Path("e2e/nav-reselect.spec.ts")] = (HERE / "nav-reselect.spec.ts").read_text(encoding="utf-8")

    if "/received-albums" in files[top] or "shell.navBar.tabs.browse" in files[top]:
        raise RuntimeError("Browse header still contains a title or an Albums link")
    if files[inbox].count('href="/received-albums"') != 1 or "/received-albums" in files[layout]:
        raise RuntimeError("Expected exactly one Albums link owned by the inbox")

    changed = [path for path, body in files.items() if not (root / path).exists() or read(path) != body]
    if check and changed:
        raise RuntimeError(f"Navigation patch is out of date: {changed}")
    for path in changed:
        (root / path).write_text(files[path], encoding="utf-8", newline="\n")
    if stage and not check:
        subprocess.run(["git", "-C", str(root), "add", "--", *[path.as_posix() for path in files]], check=True)
    print(f"Navigation: {len(changed)} changed, {len(files)} verified.")


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("--no-stage", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    apply(args.root, stage=not args.no_stage, check=args.check)
