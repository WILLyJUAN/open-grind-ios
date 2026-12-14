import { flushSync } from "svelte";

const rows = '[data-slot="message"][data-message-id]';
const bounded = (scroller: HTMLElement, top: number) =>
	Math.max(0, Math.min(top, scroller.scrollHeight - scroller.clientHeight));

/** Capture at commit, after the user's most recent scroll (not before fetch). */
export function keepHistoryAnchor(scroller: HTMLElement, apply: () => void, moved: () => void) {
	const viewport = () => scroller.getBoundingClientRect();
	const oldTop = scroller.scrollTop;
	const oldHeight = scroller.scrollHeight;
	const box = viewport();
	const style = getComputedStyle(scroller);
	const upper = box.top + (Number.parseFloat(style.scrollPaddingTop) || 0);
	const lower = box.bottom - (Number.parseFloat(style.scrollPaddingBottom) || 0);
	const original = Array.from(scroller.querySelectorAll<HTMLElement>(rows)).find((row) => {
		const bounds = row.getBoundingClientRect();
		return bounds.bottom > upper && bounds.top < lower;
	});
	const id = original?.dataset.messageId;
	const inContent = (row: HTMLElement) => row.getBoundingClientRect().top - viewport().top + scroller.scrollTop;
	let position = original ? inContent(original) : undefined;
	const find = () => original && scroller.contains(original) ? original
		: id ? Array.from(scroller.querySelectorAll<HTMLElement>(rows)).find((row) => row.dataset.messageId === id) : undefined;
	const compensate = () => {
		const row = find();
		if (!row || position === undefined) return false;
		const next = inContent(row);
		const delta = next - position;
		position = next;
		if (Math.abs(delta) >= 0.5) {
			scroller.scrollTop = bounded(scroller, scroller.scrollTop + delta);
			moved();
		}
		return true;
	};
	apply();
	flushSync();
	if (!compensate()) {
		scroller.scrollTop = bounded(scroller, oldTop + scroller.scrollHeight - oldHeight);
		moved();
	}
	const content = scroller.querySelector("[data-refresh-content]");
	if (!find() || !content || typeof ResizeObserver === "undefined") return () => {};
	// Track changes above the reader's row, not its absolute viewport location.
	const observer = new ResizeObserver(() => { if (scroller.isConnected) compensate(); });
	observer.observe(content);
	const timer = setTimeout(() => observer.disconnect(), 3200);
	return () => { clearTimeout(timer); observer.disconnect(); };
}
