// @vitest-environment jsdom
import { afterEach, expect, it, vi } from "vitest";
import { keepHistoryAnchor } from "./history-anchor.ts";

function fixture() {
	let y = 180;
	let height = 1100;
	let onResize: () => void = () => {};
	vi.stubGlobal("ResizeObserver", class {
		constructor(callback: () => void) { onResize = callback; }
		observe() {}
		disconnect() {}
	});
	const scroller = document.createElement("div");
	scroller.scrollTop = 100;
	scroller.innerHTML = '<div data-refresh-content><div data-slot="message" data-message-id="read"></div></div>';
	document.body.append(scroller);
	Object.defineProperty(scroller, "clientHeight", { value: 300 });
	Object.defineProperty(scroller, "scrollHeight", { get: () => height });
	scroller.getBoundingClientRect = () => new DOMRect(0, 0, 320, 300);
	const row = scroller.querySelector<HTMLElement>("[data-message-id]")!;
	const measure = () => new DOMRect(0, y - scroller.scrollTop, 320, 50);
	row.getBoundingClientRect = measure;
	return { scroller, row, resize: () => onResize(), measure, insert: (pixels: number) => { y += pixels; height += pixels; } };
}
afterEach(() => { document.body.innerHTML = ""; vi.unstubAllGlobals(); });

it("holds the current message after a prepend and keeps the next drag when media above it expands", () => {
	const f = fixture();
	f.scroller.scrollTop = 125; // the reader moved after the request started
	const before = f.measure().top;
	const stop = keepHistoryAnchor(f.scroller, () => f.insert(210), () => {});
	expect(f.measure().top).toBe(before);
	f.scroller.scrollTop += 29;
	const afterDrag = f.measure().top;
	f.insert(96);
	f.resize();
	expect(f.measure().top).toBe(afterDrag);
	stop();
});

it("restores a keyed row replaced during a page update", () => {
	const f = fixture();
	const before = f.measure().top;
	const stop = keepHistoryAnchor(f.scroller, () => {
		const replacement = f.row.cloneNode() as HTMLElement;
		replacement.getBoundingClientRect = f.measure;
		f.row.replaceWith(replacement);
		f.insert(140);
	}, () => {});
	expect(f.measure().top).toBe(before);
	stop();
});


it("does not fight an active reading gesture", () => {
	const f = fixture();
	const stop = keepHistoryAnchor(f.scroller, () => f.insert(100), () => {}, { shouldCompensate: () => false });
	expect(f.scroller.scrollTop).toBe(100);
	stop();
});

it("does not guess a scroll position when an existing row disappears", () => {
	const f = fixture();
	const stop = keepHistoryAnchor(f.scroller, () => {
		f.row.remove();
		f.insert(100);
	}, () => {}, { prepend: true });
	expect(f.scroller.scrollTop).toBe(100);
	stop();
});
