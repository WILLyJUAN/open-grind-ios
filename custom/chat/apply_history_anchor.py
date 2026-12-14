"""Fix paged chat positioning in the pinned upstream checkout."""
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(sys.argv[1])
HERE = Path(__file__).resolve().parent
dest = ROOT / "src/routes/(protected)/chat/[conversationId]"
files = []
def edit(path, pairs):
    filename = dest / path
    text = filename.read_text(encoding="utf-8")
    for old, new in pairs:
        if new in text:
            continue
        if text.count(old) != 1:
            raise RuntimeError(f"Unexpected pagination source in {path}: {old[:70]!r}")
        text = text.replace(old, new, 1)
    filename.write_text(text, encoding="utf-8", newline="\n")
    files.append(filename)

edit("conversation-state.svelte.ts", [
    ('historyRevision = $state(0);', '''historyRevision = $state(0);
	historyCommit: ((apply: () => void) => void | Promise<void>) | undefined;'''),
    ('if (this.#destroyed) return;\n\t\t\tcommit(() => {\n\t\t\t\tthis.historyRevision++;', '''if (this.#destroyed) return;
			const around = this.historyCommit ?? commit;
			await around(() => {
				if (this.#destroyed) return;
				this.historyRevision++;'''),
])
edit("messages/message/Message.svelte", [
    ('data-slot="message"', 'data-slot="message"\n\tdata-message-id={message.messageId}'),
])
edit("messages/ConversationMessages.svelte", [
    ('import MessagesList from', 'import { keepHistoryAnchor } from "./history-anchor.ts";\n\timport MessagesList from'),
    ('''async function scrollToRest(behavior: ScrollBehavior) {
		await tick();
		atFloor''', '''let inputRevision = 0;
	async function scrollToRest(behavior: ScrollBehavior) {
		const state = conversationState;
		const history = state.historyRevision;
		const input = inputRevision;
		await tick();
		if (conversationState !== state || state.historyRevision !== history || inputRevision !== input) return;
		atFloor'''),
    ('''function onContainerScroll() {
		if (!readerScrolled()) return;''', '''let lastUserScroll = -Infinity;
	let touching = false;
	function noteTouchStart() {
		touching = true;
		inputRevision++;
	}
	function noteTouchEnd(event: TouchEvent) {
		touching = event.touches.length > 0;
		lastUserScroll = performance.now();
	}
	function onContainerScroll() {
		if (!readerScrolled()) return;
		lastUserScroll = performance.now();
		inputRevision++;'''),
    ('''let scrollDone = false;''', '''$effect(() => {
		const scroller = container;
		const state = conversationState;
		if (!scroller) return;
		let stop: (() => void) | undefined;
		let mounted = true;
		const preserve = async (apply: () => void) => {
			// Never write scrollTop while the reader is dragging or iOS is still
			// coasting. Keep the fetch locked while the page waits to be applied.
			while (mounted && !document.hidden
				&& (touching || performance.now() - lastUserScroll < 160)) {
				await new Promise<void>((resolve) => setTimeout(resolve, 32));
			}
			if (!mounted || container !== scroller || conversationState !== state) { apply(); return; }
			stop?.();
			const distance = floorDistance();
			if (scrollingToRest) endScrollingToRest();
			stop = keepHistoryAnchor(scroller, apply, () => {
				ownScrollTop = scroller.scrollTop;
				recordRestingPlace();
			});
			if (distance <= FLOOR_SLOP_PX) {
				scroller.scrollTop = Math.max(0, scroller.scrollHeight - scroller.clientHeight - Math.max(0, distance));
				ownScrollTop = scroller.scrollTop;
			}
			recordRestingPlace();
		};
		state.historyCommit = preserve;
		scroller.addEventListener("touchstart", noteTouchStart, { passive: true });
		scroller.addEventListener("touchend", noteTouchEnd, { passive: true });
		scroller.addEventListener("touchcancel", noteTouchEnd, { passive: true });
		const resetTouch = () => { touching = false; };
		window.addEventListener("blur", resetTouch);
		document.addEventListener("visibilitychange", resetTouch);
		return () => {
			mounted = false;
			scroller.removeEventListener("touchstart", noteTouchStart);
			scroller.removeEventListener("touchend", noteTouchEnd);
			scroller.removeEventListener("touchcancel", noteTouchEnd);
			window.removeEventListener("blur", resetTouch);
			document.removeEventListener("visibilitychange", resetTouch);
			stop?.();
			if (state.historyCommit === preserve) state.historyCommit = undefined;
		};
	});

	let scrollDone = false;'''),
    ("<ConversationPaginationSentinel {container} />", "<ConversationPaginationSentinel />"),
])
sentinel = dest / "messages/ConversationPaginationSentinel.svelte"
text = sentinel.read_text(encoding="utf-8")
if 'void conversationState.loadMore();' not in text:
    start = text.index('\timport { flushSync }')
    end = text.index('</script>')
    text = text[:start] + '''	import { observeIntersection } from "#lib/util/observe-intersection.ts";
	import { getConversationState } from "../conversation-state.svelte";

	const conversationState = $derived(getConversationState()());
	function loadMore() { void conversationState.loadMore(); }
''' + text[end:]
    sentinel.write_text(text, encoding="utf-8", newline="\n")
files.append(sentinel)
for name in ("history-anchor.ts", "history-anchor.test.ts"):
    dst = dest / "messages" / name
    shutil.copyfile(HERE / name, dst)
    files.append(dst)
if "--stage" in sys.argv:
    subprocess.run(["git", "-C", str(ROOT), "add", "--", *[str(p.relative_to(ROOT)) for p in files]], check=True)
