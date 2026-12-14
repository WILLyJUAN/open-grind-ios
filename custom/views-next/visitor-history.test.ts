// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/svelte";
import OpenedVisitorHistory from "./OpenedVisitorHistory.svelte";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { clearAccountCaches } from "#lib/api/account-caches.ts";
import { markProfileUnviewable } from "#lib/api/users/profile-viewability.ts";
import type { ViewerProfile } from "#lib/model/interest/views.ts";
import {
	clearOpenedVisitorHistory, openedVisitorHistory, rememberVisibleVisitors, removeOpenedVisitor,
} from "./opened-visitor-history.ts";
import { getViewsState } from "./views-state.svelte";

const m = vi.hoisted(() => ({
	account: 91 as number | null, getViews: vi.fn(), blocks: vi.fn(), hides: vi.fn(),
	refreshProfile: vi.fn(), recordProfileView: vi.fn(),
}));
vi.mock("$app/navigation", () => ({ goto: vi.fn() }));
vi.mock("#lib/components/profile/ProfileMiniCard.svelte", () => ({ default: () => {} }));
vi.mock("#lib/api/current-session.ts", () => ({ signedInProfileIdSnapshot: () => m.account }));
vi.mock("#lib/api/browse/blocks.ts", () => ({ getBlockedUsers: m.blocks }));
vi.mock("#lib/api/browse/hides.ts", () => ({ getHiddenUsers: m.hides }));
vi.mock("#lib/api/browse/unviewable-profiles.ts", () => ({ markBlockedAndHiddenProfilesUnviewable: () => {} }));
vi.mock("#lib/api/interest/views.ts", () => ({ getViews: m.getViews, recordProfileView: m.recordProfileView }));
vi.mock("#lib/api/settings/account.ts", () => ({ getAccountPreferences: vi.fn(), setAccountPreferences: vi.fn() }));
vi.mock("#lib/api/users/profiles.ts", () => ({ onProfileEdit: () => () => {}, refreshProfile: m.refreshProfile }));
vi.mock("#lib/api/error-toast.ts", () => ({ showErrorToast: vi.fn() }));
vi.mock("#lib/util/reconcile.ts", () => ({ reconciler: { subscribe: () => () => {} } }));
vi.mock("#lib/ws.svelte.ts", () => ({
	viewedMeV1NewViewReceivedEventSchema: {}, ws: { on: async () => () => {} },
}));
const key = "open-grind:opened-view-profiles:v1:91";
const day = 86400000;
const now = Date.now();
function viewer(profileId: number, lastViewed: number | null = now - 1000): ViewerProfile {
	return {
		profileId, lastViewed, displayName: "Synthetic", profileImageMediaHash: "a".repeat(40),
		isFavorite: false, isSecretAdmirer: false, onlineUntil: null, distance: null,
		viewedCount: { totalCount: 1, maxDisplayCount: 4 },
	};
}
const save = (profiles: ViewerProfile[]) => rememberVisibleVisitors(profiles, 91, () => true);

beforeEach(() => {
	m.account = 91;
	m.blocks.mockResolvedValue([]);
	m.hides.mockResolvedValue([]);
	localStorage.clear();
});
afterEach(() => {
	cleanup();
	clearAccountCaches();
	vi.clearAllMocks();
	vi.restoreAllMocks();
});

describe("visitor history", () => {
	it("imports the authenticated snapshot automatically, never previews, private rows or profile lookups", async () => {
		m.blocks.mockResolvedValue([{ profileId: 2 }]);
		m.hides.mockResolvedValue([{ profileId: 3 }]);
		m.getViews.mockResolvedValue({
			profiles: [viewer(1), viewer(2), viewer(3), viewer(91), viewer(-1),
				{ ...viewer(4), isSecretAdmirer: true }],
			previews: [viewer(5)],
		});
		const state = getViewsState(91);
		await vi.waitFor(() => expect(state.historyProfiles.map(p => p.profileId)).toEqual([1]));
		expect(JSON.parse(localStorage.getItem(key)!)).toEqual([{ profileId: 1, openedAt: now - 1000 }]);
		expect(m.getViews).toHaveBeenCalledTimes(1);
		expect(m.refreshProfile).not.toHaveBeenCalled();
		expect(m.recordProfileView).not.toHaveBeenCalled();
		m.getViews.mockResolvedValue({ profiles: [], previews: [viewer(6)] });
		await state.refresh();
		expect(state.historyProfiles).toEqual([]);
		expect(openedVisitorHistory().map(p => p.profileId)).toEqual([1]);
		markProfileUnviewable(1);
		expect(localStorage.getItem(key)).toBe("[]");
	});

	it("updates an already open History without a click and disables unavailable entries", async () => {
		const ui = render(OpenedVisitorHistory, { props: { current: [], unavailable: false } });
		expect(screen.getByText(/Visible visitors will appear/)).toBeTruthy();
		const confirmed = await save([viewer(6)]);
		await ui.rerender({ current: confirmed ?? [], unavailable: false });
		const button = screen.getByRole("button", { name: "Open profile" }) as HTMLButtonElement;
		expect(button.disabled).toBe(false);
		await ui.rerender({ current: [], unavailable: false });
		expect(button.disabled).toBe(true);
		button.click();
		expect(m.refreshProfile).not.toHaveBeenCalled();
		expect(m.recordProfileView).not.toHaveBeenCalled();
	});

	it("keeps the latest visit once, expires old rows and caps at 100", async () => {
		await save([viewer(10, now - 2 * day), viewer(10), viewer(11, now - 31 * day), viewer(12, now + day)]);
		expect(openedVisitorHistory()).toEqual([{ profileId: 10, openedAt: now - 1000 }]);
		await save(Array.from({ length: 120 }, (_, i) => viewer(200 + i, now - 100 - i)));
		expect(openedVisitorHistory()).toHaveLength(100);
		expect(openedVisitorHistory().at(-1)?.profileId).toBe(299);
	});

	it("respects remove and clear across refresh, and saves a later visit", async () => {
		vi.spyOn(Date, "now").mockReturnValue(now);
		await save([viewer(1), viewer(2, null)]);
		expect(removeOpenedVisitor(1)).toBe(true);
		await save([viewer(1), viewer(2, null)]);
		expect(openedVisitorHistory().map(p => p.profileId)).toEqual([2]);
		expect(clearOpenedVisitorHistory()).toBe(true);
		await save([viewer(1), viewer(2, null)]);
		expect(openedVisitorHistory()).toEqual([]);
		vi.spyOn(Date, "now").mockReturnValue(now + 500);
		await save([viewer(3, now + 200)]);
		expect(openedVisitorHistory().map(p => p.profileId)).toEqual([3]);
	});

	it("rejects stale checks and isolates each account even if sessions change mid-request", async () => {
		await save([viewer(1)]);
		const task = save([viewer(2)]);
		m.account = 92;
		expect(await task).toBeNull();
		expect(openedVisitorHistory()).toEqual([]);
		expect(await save([viewer(3)])).toBeNull();
		m.account = 91;
		expect(openedVisitorHistory().map(p => p.profileId)).toEqual([1]);
		const logout = save([viewer(3)]);
		clearAccountCaches();
		expect(await logout).toBeNull();
		expect(localStorage.getItem(key)).toBeNull();
	});

	it("fails closed on block lookup failure, removes newly hidden visitors and ignores unviewable IDs", async () => {
		m.blocks.mockRejectedValueOnce(new Error("offline"));
		expect(await save([viewer(7)])).toBeNull();
		expect(localStorage.getItem(key)).toBeNull();
		await save([viewer(7)]);
		markProfileUnviewable(8);
		m.hides.mockResolvedValue([{ profileId: 7 }]);
		await save([viewer(7), viewer(8)]);
		expect(openedVisitorHistory()).toEqual([]);
	});
});
