import { describe, expect, it, vi } from "vitest";

import { onTabReselect, reselectTab } from "./tab-reselect";

describe("active tab scroll targets", () => {
	it("keeps Browse and inbox independent, excluding conversation pages", () => {
		const browse = vi.fn();
		const inbox = vi.fn();
		const offBrowse = onTabReselect("/", browse);
		const offInbox = onTabReselect("/chat", inbox);
		try {
			reselectTab("/chat/1:2");
			reselectTab("/interest/taps");
			expect(inbox).not.toHaveBeenCalled();
			expect(browse).not.toHaveBeenCalled();
			reselectTab("/");
			expect(browse).toHaveBeenCalledTimes(1);
			expect(inbox).not.toHaveBeenCalled();
			reselectTab("/chat");
			expect(inbox).toHaveBeenCalledTimes(1);
			expect(browse).toHaveBeenCalledTimes(1);
		} finally {
			offBrowse();
			offInbox();
		}
	});

	it("ignores stale teardown and forgets the last unmounted list", () => {
		const old = vi.fn();
		const live = vi.fn();
		const offOld = onTabReselect("/chat", old);
		const offLive = onTabReselect("/chat", live);
		offOld();
		reselectTab("/chat");
		offLive();
		reselectTab("/chat");
		expect(old).not.toHaveBeenCalled();
		expect(live).toHaveBeenCalledTimes(1);
	});
});
