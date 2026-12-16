"""Keep the reading anchor across history and live timeline updates."""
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
            raise RuntimeError(f"Unexpected pagination source in {path}: {old[:100]!r}")
        text = text.replace(old, new, 1)
    filename.write_text(text, encoding="utf-8", newline="\n")
    files.append(filename)

edit("conversation-state.svelte.ts", [
    ('historyRevision = $state(0);', '''historyRevision = $state(0);
	historyCommit: ((apply: () => void) => void | Promise<void>) | undefined;
	timelineCommit: ((apply: () => void) => void) | undefined;'''),
    ('if (this.#destroyed) return;\n\t\t\tcommit(() => {\n\t\t\t\tthis.historyRevision++;', '''if (this.#destroyed) return;
			const around = this.historyCommit ?? ((apply: () => void) => apply());
			await around(() => commit(() => {
				if (this.#destroyed) return;
				this.historyRevision++;'''),
    ('''				this.#syncCache();
			});
		} catch (error) {
			if (this.#destroyed) return;
			console.error(error);''', '''				this.#syncCache();
			}));
		} catch (error) {
			if (this.#destroyed) return;
			console.error(error);'''),
    ('''	#commitMessages(messages: OptimisticMessage[]): void {
		this.messages = messages;
		this.#updatePreview();
		this.#syncCache();
	}''', '''	#commitMessages(messages: OptimisticMessage[]): void {
		const apply = () => {
			this.messages = messages;
			this.#updatePreview();
			this.#syncCache();
		};
		if (this.timelineCommit) this.timelineCommit(apply);
		else apply();
	}'''),
])
edit("messages/message/Message.svelte", [
    ('data-slot="message"', 'data-slot="message"\n\tdata-message-id={message.messageId}'),
])
edit("messages/ConversationMessages.svelte", [
    ('import MessagesList from', 'import { bounded, keepHistoryAnchor } from "./history-anchor.ts";\n\timport MessagesList from'),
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
		let idleTimer: ReturnType<typeof setTimeout> | undefined;
		let mounted = true;
		const formerAnchor = scroller.style.getPropertyValue("overflow-anchor");
		scroller.style.setProperty("overflow-anchor", "none");
		let pending: (() => void) | undefined;
		const canAdjust = () => mounted && !document.hidden && !touching
			&& performance.now() - lastUserScroll >= 140;
		const track = (apply: () => void, prepend = false) => {
			stop?.();
			stop = undefined;
			if (!mounted || document.hidden || container !== scroller || conversationState !== state) { apply(); return; }
			if (atFloor) {
				apply();
				const input = inputRevision;
				void tick().then(() => {
					if (mounted && container === scroller && atFloor && !touching && input === inputRevision) {
						holdFloor(scroller);
						ownScrollTop = scroller.scrollTop;
						recordRestingPlace();
					}
				});
				return;
			}
			if (scrollingToRest) endScrollingToRest();
			stop = keepHistoryAnchor(scroller, apply, () => {
				ownScrollTop = scroller.scrollTop;
				recordRestingPlace();
			}, { prepend, shouldCompensate: canAdjust });
			recordRestingPlace();
		};
		const idle = () => {
			clearTimeout(idleTimer);
			if (!mounted || document.hidden) {
				const job = pending; pending = undefined; job?.(); return;
			}
			if (touching || (atFloor && !pending)) return;
			idleTimer = setTimeout(() => {
				if (!canAdjust()) return;
				const job = pending;
				pending = undefined;
				if (job) job();
				else if (!atFloor) track(() => {});
			}, Math.max(1, 145 - (performance.now() - lastUserScroll)));
		};
		const preserve = (apply: () => void) => {
			if (canAdjust() || document.hidden || !mounted) { track(apply, true); return; }
			return new Promise<void>(resolve => {
				pending = () => { try { track(apply, true); } finally { resolve(); } };
				idle();
			});
		};
		const onStart = () => { clearTimeout(idleTimer); stop?.(); stop = undefined; };
		state.historyCommit = preserve;
		state.timelineCommit = apply => track(apply);
		scroller.addEventListener("touchstart", noteTouchStart, { passive: true });
		scroller.addEventListener("touchstart", onStart, { passive: true });
		scroller.addEventListener("touchend", noteTouchEnd, { passive: true });
		scroller.addEventListener("touchcancel", noteTouchEnd, { passive: true });
		scroller.addEventListener("scroll", idle, { passive: true });
		scroller.addEventListener("touchend", idle, { passive: true });
		scroller.addEventListener("touchcancel", idle, { passive: true });
		const resetTouch = () => { touching = false; idle(); };
		window.addEventListener("blur", resetTouch);
		document.addEventListener("visibilitychange", resetTouch);
		return () => {
			mounted = false;
			if (formerAnchor) scroller.style.setProperty("overflow-anchor", formerAnchor);
			else scroller.style.removeProperty("overflow-anchor");
			clearTimeout(idleTimer);
			const job = pending; pending = undefined; job?.();
			scroller.removeEventListener("touchstart", noteTouchStart);
			scroller.removeEventListener("touchstart", onStart);
			scroller.removeEventListener("touchend", noteTouchEnd);
			scroller.removeEventListener("touchcancel", noteTouchEnd);
			scroller.removeEventListener("scroll", idle);
			scroller.removeEventListener("touchend", idle);
			scroller.removeEventListener("touchcancel", idle);
			window.removeEventListener("blur", resetTouch);
			document.removeEventListener("visibilitychange", resetTouch);
			stop?.();
			if (state.historyCommit === preserve) state.historyCommit = undefined;
			state.timelineCommit = undefined;
		};
	});

	let scrollDone = false;'''),
    ('''firstMessage.senderId === conversationState.ourProfileId ||
				untrack(() => atFloor)''', '''untrack(() => atFloor)'''),
    ('''const intended = readerScrollTop - heightChange;
		scroller.scrollTop = intended;''', '''const intended = bounded(scroller, readerScrollTop - heightChange);
		scroller.scrollTop = intended;'''),
    ('''recordRestingPlace(intended);''', '''recordRestingPlace(scroller.scrollTop);'''),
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
