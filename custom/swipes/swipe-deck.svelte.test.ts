// @vitest-environment jsdom
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/svelte";
import { rendered } from "#lib/grid/grid-test-helpers.ts";
import { candidates, direction, swipeHistory, defaultGreeting, neighbourMeans } from "./swipe-deck.ts";
import SwipeDeck from "./SwipeDeck.svelte";

const env = vi.hoisted(() => ({
	me: 42, rows: [] as ReturnType<typeof rendered>[], blocked: new Set<number>(),
	get: vi.fn(), send: vi.fn(), block: vi.fn(), visit: vi.fn(), remove: vi.fn(), invalidate: vi.fn(),
}));
vi.mock("#lib/grid/grid-state.svelte.ts", () => ({
	gridState: { get profiles() { return env.rows; }, paging: {}, onStartOver: () => () => {} },
}));
vi.mock("#lib/api/current-session.ts", () => ({ signedInProfileIdSnapshot: () => env.me }));
vi.mock("#lib/api/users/profiles.ts", () => ({ getProfile: env.get, isUnviewableProfileError: () => false }));
vi.mock("#lib/api/users/profile-viewability.ts", () => ({ isProfileViewable: (id: number) => !env.blocked.has(id) }));
vi.mock("#lib/api/browse/blocks.ts", () => ({ blockUser: env.block }));
vi.mock("#lib/api/messaging/messages.ts", () => ({ sendMessage: env.send }));
vi.mock("#lib/chat/conversations-context.svelte.ts", () => ({ getOrCreateConversationsState: () => ({
	entries: [], invalidateConversation: env.invalidate, ensureLoaded: vi.fn(), remove: env.remove,
}) }));
vi.mock("#lib/util/media.ts", () => ({ profileMediaUrl: ({ mediaHash }: {mediaHash: string}) => "/" + mediaHash }));
vi.mock("#lib/components/mature-content/mature-content.ts", () => ({ matureContentCovered: () => false }));
vi.mock("#lib/app-data/preferences.svelte.ts", () => ({ preferencesSnapshot: () => ({ units: "metric" }) }));
vi.mock("../profile/[profileId]/record-visit", () => ({ recordProfileVisit: env.visit }));
vi.mock("#lib/i18n/index.ts", async (original) => ({
	...await original<typeof import("#lib/i18n/index.ts")>(), getLocale: () => "en",
}));

function row(id: number, distance: number | null) {
	return { ...rendered({ id }), profilePhotosHashes: ["p" + id], distance };
}
function full(id: number) {
	return { profileId: id, displayName: "Name" + id, age: 28, aboutMe: "About " + id,
		medias: [{ mediaHash: "p" + id }, { mediaHash: "extra" + id }] };
}
async function photo(id: number) {
	const img = await screen.findByAltText("Name" + id);
	await fireEvent.load(img);
	return img;
}
beforeEach(() => {
	vi.resetAllMocks();
	localStorage.clear();
	env.me = 42;
	env.blocked.clear();
	env.rows = [row(7, 50), row(8, 2), row(9, null)];
	env.get.mockImplementation(async (id: number) => full(id));
	env.block.mockImplementation(async ({ profileId }) => { env.blocked.add(profileId); });
	env.send.mockResolvedValue({});
});
it("uses Smart Nearby slots for hidden distances even after a swipe", () => {
	const rows = [row(1, 800), row(2, null), row(3, 15), row(4, null), row(5, 120)];
	expect(candidates(rows, 42, new Set(), null).map(r => r.id)).toEqual([3,2,5,4,1]);
	expect(candidates(rows, 42, new Set([3]), null).map(r => r.id)).toEqual([2,5,4,1]);
	expect(candidates(rows, 42, new Set(), null)[1]?.distance).toBeNull();
});
afterEach(cleanup);

it("brackets hidden distances using real neighbours only and never extrapolates", () => {
	const rows = [row(1,null),row(2,50),row(3,null),row(4,null),row(5,150),row(6,null)];
	expect([...neighbourMeans(rows)]).toEqual([[3,100],[4,100]]);
	expect(rows[2]?.distance).toBeNull();
	expect([...neighbourMeans([row(1,0),row(2,null),row(3,31)])]).toEqual([[2,16]]);
	expect(neighbourMeans([row(1,null),row(2,null)]).size).toBe(0);
});
it("shows approximate distance for a hidden profile between two known profiles", async () => {
	env.rows = [row(7,50), row(9,null), row(8,150)];
	render(SwipeDeck);
	await photo(7);
	await fireEvent.click(screen.getByRole("button", { name: "Send" }));
	await photo(9);
	expect(screen.getByTitle(/Average for nearby cards/).textContent).toMatch(/≈\s*100/);
});

it("sorts by actual distance and drops self, duplicates, seen, chats and blank photos", () => {
	const rows = [...env.rows, row(8, 2), row(42, 1), row(3, 0), row(4, 8),
		{ ...row(6, 1), hasChattedInLast24Hrs: true }, rendered({ id: 11 }),
		{ ...row(12, 1), profilePhotosHashes: [" "] }];
	expect(candidates(rows, 42, new Set([3]), new Set([4])).map(r => r.id)).toEqual([9,8,7]);
	expect(candidates(rows, 42, new Set([3]), null).map(r => r.id)).toEqual([9,6,8,4,7]);
	expect(rows[0]?.id).toBe(7);
});
it("requires a deliberate horizontal swipe", () => {
	expect(direction(110, 6, 360)).toBe("send");
	expect(direction(-110, 0, 360)).toBe("block");
	expect(direction(110, 110, 360)).toBeNull();
	expect(direction(55, 1, 360)).toBeNull();
	expect(direction(150, 1, 0)).toBeNull();
});
it("preloads without visiting the next profile and advances on confirmed send", async () => {
	render(SwipeDeck);
	await photo(8);
	expect(screen.getByText("About 8")).toBeTruthy();
	expect(env.visit).toHaveBeenCalledExactlyOnceWith({ profileId: 8, ourProfileId: 42 });
	expect(env.get).toHaveBeenCalledWith(7);
	const button = screen.getByRole("button", { name: "Send" });
	await fireEvent.click(button);
	await photo(7);
	expect(env.send).toHaveBeenCalledExactlyOnceWith({ toUserId: 8, message: { type: "Text", body: { text: defaultGreeting } } });
	expect(env.invalidate).toHaveBeenCalledWith("8:42");
	expect(env.block).not.toHaveBeenCalled();
});
it("blocks without confirmation and keeps history separate for each account", async () => {
	render(SwipeDeck);
	await photo(8);
	await fireEvent.click(screen.getByRole("button", { name: "Block" }));
	await photo(7);
	expect(env.block).toHaveBeenCalledExactlyOnceWith({ profileId: 8 });
	expect(env.remove).toHaveBeenCalledWith("8:42");
	expect(env.send).not.toHaveBeenCalled();
	expect(swipeHistory(42).seen.has(8)).toBe(true);
	expect(swipeHistory(43).seen.size).toBe(0);
	cleanup();
	env.blocked.clear();
	render(SwipeDeck);
	await photo(9);
});
it("keeps the same card if delivery fails and never retries by itself", async () => {
	env.send.mockRejectedValueOnce(new Error("offline"));
	render(SwipeDeck);
	await photo(8);
	await fireEvent.click(screen.getByRole("button", { name: "Send" }));
	expect(await screen.findByText(/Send not confirmed/)).toBeTruthy();
	expect(screen.getByText("About 8")).toBeTruthy();
	expect(env.send).toHaveBeenCalledOnce();
});
it("skips empty full profiles, cycles pictures and respects the greeting and chat filter", async () => {
	env.get.mockImplementation(async (id: number) => id === 8 ? { ...full(id), medias: [] } :
		{ ...full(id), lastChatTimestamp: id === 7 ? 100 : null });
	render(SwipeDeck);
	await photo(7);
	await fireEvent.click(screen.getByRole("button", { name: "Next photo" }));
	expect(screen.getByAltText("Name7").getAttribute("src")).toBe("/extra7");
	await fireEvent.click(screen.getByRole("button", { name: "Swipe settings" }));
	await fireEvent.input(screen.getByRole("textbox"), { target: { value: " Hola! " } });
	await fireEvent.click(screen.getByRole("checkbox"));
	await fireEvent.click(screen.getByRole("button", { name: "Apply" }));
	await photo(9);
	await fireEvent.click(screen.getByRole("button", { name: "Send" }));
	expect(env.send).toHaveBeenCalledWith({ toUserId: 9, message: { type: "Text", body: { text: "Hola!" } } });
	expect(swipeHistory(42).hideChats).toBe(true);
});
it("locks the action to the tapped profile while a request is pending", async () => {
	let done!: () => void;
	env.send.mockImplementation(() => new Promise<void>(resolve => { done = resolve; }));
	render(SwipeDeck);
	await photo(8);
	const send = screen.getByRole("button", { name: "Send" });
	await fireEvent.click(send);
	await fireEvent.click(send);
	await fireEvent.click(screen.getByRole("button", { name: "Block" }));
	expect(env.send).toHaveBeenCalledOnce();
	expect(env.block).not.toHaveBeenCalled();
	done();
	await photo(7);
});
