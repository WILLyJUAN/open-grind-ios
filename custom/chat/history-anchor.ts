import { flushSync } from "svelte";

const rows = '[data-slot="message"][data-message-id]';
export const bounded = (scroller: HTMLElement, top: number) =>
	Math.max(0, Math.min(top, Math.max(0, scroller.scrollHeight - scroller.clientHeight)));

type Options = {
	prepend?: boolean;
	observe?: boolean;
	shouldCompensate?: () => boolean;
};

/** Rows are chronological; binary search avoids measuring every loaded row. */
export function firstVisibleMessage(scroller: HTMLElement): HTMLElement | undefined {
	const box = scroller.getBoundingClientRect();
	const style = getComputedStyle(scroller);
	const upper = box.top + (Number.parseFloat(style.scrollPaddingTop) || 0);
	const lower = box.bottom - (Number.parseFloat(style.scrollPaddingBottom) || 0);
	const list = scroller.querySelectorAll<HTMLElement>(rows);
	let lo = 0, hi = list.length;
	while (lo < hi) {
		const mid = (lo + hi) >>> 1;
		if (list[mid]!.getBoundingClientRect().bottom <= upper) lo = mid + 1;
		else hi = mid;
	}
	const row = list[lo];
	return row && row.getBoundingClientRect().top < lower ? row : undefined;
}

/** Keep the actual reading line fixed across async commits and subsequent media
 * layout. No guessed position on a refresh/delete. Never fight a reader gesture. */
export function keepHistoryAnchor(scroller: HTMLElement, apply: () => void,
	moved: () => void, options: Options = {}) {
	const oldTop = scroller.scrollTop;
	const oldHeight = scroller.scrollHeight;
	const original = firstVisibleMessage(scroller);
	const id = original?.dataset.messageId;
	const inContent = (row: HTMLElement) => row.getBoundingClientRect().top
		- scroller.getBoundingClientRect().top + scroller.scrollTop;
	let position = original ? inContent(original) : undefined;
	const find = () => original && scroller.contains(original) ? original
		: id ? Array.from(scroller.querySelectorAll<HTMLElement>(rows))
			.find(row => row.dataset.messageId === id) : undefined;
	const compensate = () => {
		const row = find();
		if (!row || position === undefined) return false;
		const next = inContent(row);
		const delta = next - position;
		position = next;
		if (Math.abs(delta) >= 0.5 && (options.shouldCompensate?.() ?? true)) {
			scroller.scrollTop = bounded(scroller, scroller.scrollTop + delta);
			moved();
		}
		return true;
	};
	apply();
	flushSync();
	if (!compensate() && options.prepend && !id && scroller.scrollHeight > oldHeight
		&& (options.shouldCompensate?.() ?? true)) {
		scroller.scrollTop = bounded(scroller, oldTop + scroller.scrollHeight - oldHeight);
		moved();
	}
	const content = scroller.querySelector("[data-refresh-content]");
	if (options.observe === false || !find() || !content || typeof ResizeObserver === "undefined") return () => {};
	const observer = new ResizeObserver(() => {
		if (scroller.isConnected) compensate();
	});
	observer.observe(content);
	return () => observer.disconnect();
}
