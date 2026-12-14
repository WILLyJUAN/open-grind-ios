// The active list owns its scroll container. Never query the document: the
// navigation stack can also contain a covered inbox or a cloned screen.
export type ScrollTab = "/" | "/chat";

const listeners = new Map<ScrollTab, () => void>();

export function onTabReselect(
	tab: ScrollTab,
	callback: () => void,
): () => void {
	listeners.set(tab, callback);
	return () => {
		// A new screen can already be mounted before the old one is destroyed.
		if (listeners.get(tab) === callback) listeners.delete(tab);
	};
}

export function reselectTab(path: string): void {
	if (path === "/" || path === "/chat") listeners.get(path)?.();
}
