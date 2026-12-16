// Render-window optimisation: only skip layout/paint for rows that have been
// measured on-screen. No estimated spacer, discarded message, or lost focus.
export function attachTimelineWindow(list: HTMLElement) {
	if (typeof IntersectionObserver === "undefined" || typeof MutationObserver === "undefined"
		|| typeof CSS === "undefined" || !CSS.supports("content-visibility", "auto")) return;
	const root = list.closest<HTMLElement>('[data-slot="messages-scroller"]');
	if (!root) return;
	const rows = new Set<HTMLElement>();
	const seen = new WeakSet<HTMLElement>();
	const reset = (row: HTMLElement) => {
		row.style.removeProperty("content-visibility");
		row.style.removeProperty("contain-intrinsic-block-size");
	};
	const observer = new IntersectionObserver(entries => {
		for (const entry of entries) {
			const row = entry.target as HTMLElement;
			if (!rows.has(row)) continue;
			if (entry.isIntersecting) {
				reset(row);
				seen.add(row);
			} else if (seen.has(row) && !row.contains(document.activeElement)) {
				const h = row.offsetHeight;
				if (h <= 0) continue;
				row.style.setProperty("contain-intrinsic-block-size", "auto " + h + "px");
				row.style.setProperty("content-visibility", "auto");
			}
		}
	}, { root, rootMargin: "600px 0px" });
	const sync = () => {
		const current = new Set(Array.from(list.children).filter(
			(el): el is HTMLElement => el instanceof HTMLElement && el.hasAttribute("data-og-message-row")));
		for (const row of rows) if (!current.has(row)) { observer.unobserve(row); reset(row); rows.delete(row); }
		for (const row of current) if (!rows.has(row)) { rows.add(row); observer.observe(row); }
	};
	const mutations = new MutationObserver(sync);
	mutations.observe(list, { childList: true });
	sync();
	return () => { mutations.disconnect(); observer.disconnect(); for (const row of rows) reset(row); rows.clear(); };
}
