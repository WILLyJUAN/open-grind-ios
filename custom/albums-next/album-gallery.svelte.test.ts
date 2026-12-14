// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from "@testing-library/svelte";
import { afterEach, expect, it, vi } from "vitest";
import { clearOpenedAlbums, rememberShares } from "#lib/chat/opened-albums.ts";
import type { ApiResponseMessage } from "#lib/model/messaging/messages.ts";
import Gallery from "../../../routes/(protected)/received-albums/+page.svelte";

const mocks = vi.hoisted(() => ({ one: vi.fn(), open: vi.fn(), load: vi.fn(), invoke: vi.fn(), inbox: vi.fn() }));
vi.mock("@tauri-apps/api/core", () => ({ invoke: mocks.invoke, convertFileSrc: (p: string) => "ogmedia://localhost/" + p }));
vi.mock("#lib/api/current-session.ts", () => ({ signedInProfileIdSnapshot: () => 42 }));
vi.mock("#lib/platform/os.ts", () => ({ currentPlatform: () => "ios" }));
vi.mock("#lib/api/messaging/messages.ts", () => ({ getSingleMessage: mocks.one }));
vi.mock("#lib/api/messaging/conversations.ts", () => ({ getConversations: mocks.inbox }));
vi.mock("#lib/components/album/album-lightbox.ts", () => ({ loadAlbumSlides: mocks.load, openAlbumLightbox: mocks.open }));
vi.mock("#lib/components/mature-content/mature-content.ts", () => ({ matureContentCovered: () => false }));
vi.mock("#lib/util/history.ts", () => ({ goBack: vi.fn() }));

const msg = { type: "Album", senderId: 7, messageId: "m", conversationId: "42:7", timestamp: 91, unsent: false,
	body: { ownerProfileId: 7, albumId: 8, coverUrl: null, isViewable: true, expiresAt: null, expirationType: "INDEFINITE" },
} as ApiResponseMessage;
afterEach(() => { cleanup(); clearOpenedAlbums(); vi.resetAllMocks(); });

it("shows one gallery, links the owner and opens the normal viewer with replies", async () => {
	rememberShares([msg], "Synthetic");
	mocks.one.mockResolvedValue({ message: msg });
	mocks.invoke.mockImplementation(async (name: string) => name === "saved_album_items" ? [] : 0);
	mocks.load.mockResolvedValue([{ url: "ogmedia://localhost/iXYZ?album=42.7.8.1", contentId: 1 }]);
	mocks.open.mockResolvedValue(undefined);
	render(Gallery, { props: { data: { ourProfileId: 42 } } });
	const link = await screen.findByRole("link", { name: "Message Synthetic" });
	expect(link.getAttribute("href")).toBe("/chat/42%3A7");
	expect(screen.queryByText("From chats")).toBeNull();
	expect(screen.queryByText("On device")).toBeNull();
	expect(screen.getByRole("button", { name: "Sync all albums" })).toBeTruthy();
	expect(mocks.inbox).not.toHaveBeenCalled();
	await fireEvent.click(screen.getByRole("button", { name: /Synthetic/ }));
	await vi.waitFor(() => expect(mocks.open).toHaveBeenCalledWith(expect.objectContaining({
		albumId: 8, cacheOwner: 7, onreply: expect.any(Function),
	})));
	await vi.waitFor(() => expect(mocks.invoke).toHaveBeenCalledWith("cache_album_block", expect.objectContaining({ offset: 0 })));
});

it("shows files already stored on the device without asking the network", async () => {
	mocks.invoke.mockResolvedValue([{ profile: 42, owner: 7, album: 8, item: 1, saved: 100, video: false, key: "a".repeat(64) }]);
	const { container } = render(Gallery, { props: { data: { ourProfileId: 42 } } });
	const img = await vi.waitFor(() => {
		const node = container.querySelector("img");
		expect(node).toBeTruthy();
		return node!;
	});
	expect(img.getAttribute("src")).toContain("saved-" + "a".repeat(64));
	expect(mocks.open).not.toHaveBeenCalled();
	expect(mocks.one).not.toHaveBeenCalled();
});

it("lists unavailable album messages as links, never as local media or a grant to download", async () => {
	if (msg.type !== "Album") throw new Error("Invalid test fixture");
	rememberShares([{ ...msg, body: { ...msg.body, expirationType: "ONE_HOUR", isViewable: false } }], "Synthetic");
	mocks.invoke.mockResolvedValue([]);
	const { container } = render(Gallery, { props: { data: { ourProfileId: 42 } } });
	const link = await screen.findByRole("link", { name: "Open chat with Synthetic" });
	expect(link.getAttribute("href")).toBe("/chat/42%3A7");
	expect(screen.getByRole("region", { name: "Albums not saved" })).toBeTruthy();
	expect(container.querySelector("img")).toBeNull();
	expect(mocks.one).not.toHaveBeenCalled();
	expect(mocks.load).not.toHaveBeenCalled();
	expect(mocks.invoke).toHaveBeenCalledExactlyOnceWith("saved_album_items");
});
