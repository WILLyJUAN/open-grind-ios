import { cleanup, fireEvent, render, screen, within } from "@testing-library/svelte";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({
	blockUser: vi.fn(), goto: vi.fn(), remove: vi.fn(), refresh: vi.fn(), showFailure: vi.fn(),
	preferences: { confirmQuickBlock: false }, visible: true,
}));
vi.mock("$app/navigation", () => ({ goto: api.goto }));
vi.mock("#lib/platform/os.ts", () => ({ currentPlatform: () => "ios" }));
vi.mock("#lib/api/browse/blocks.ts", () => ({ blockUser: api.blockUser }));
vi.mock("#lib/api/users/profile-viewability.ts", () => ({
	isProfileViewable: () => api.visible, onProfileViewabilityChange: () => () => {},
}));
vi.mock("#lib/components/report/block-failure.ts", () => ({ showBlockFailure: api.showFailure }));
vi.mock("#lib/app-data/preferences.svelte.ts", () => ({
	preferencesLoaded: () => true, preferencesSnapshot: () => api.preferences,
}));
vi.mock("#lib/chat/conversations-context.svelte.ts", () => ({
	getConversations: () => ({ remove: api.remove }),
}));
vi.mock("#lib/components/mature-content/mature-content.ts", () => ({
	matureContentCovered: () => false,
	MATURE_CONTENT_SETTING_HREF: "/settings/app/display",
}));

import ChatQuickActions from "./ChatQuickActions.svelte";
import type { ConversationState } from "../conversation-state.svelte";

function renderChat() {
	const messages = [
		{ messageId: "in", senderId: 17, type: "Image" },
		{ messageId: "out", senderId: 3, type: "Image" },
		{ messageId: "album", senderId: 17, type: "Album" },
		{ messageId: "once", senderId: 17, type: "ExpiringImage" },
	].map((m) => ({ ...m, conversationId: "fixture-chat", status: "sent", unsent: false,
		body: { url: "https://fixture.invalid/photo.jpg" } }));
	const chat = {
		profile: { profileId: 17, name: "Sample" }, ourProfileId: 3, conversationId: "fixture-chat",
		error: null, loading: false, refreshing: false, refreshFailed: false, destroyed: false,
		pageKey: null, messages, refresh: api.refresh, dynamicRefresh: { renewMedia: vi.fn() },
	} as unknown as ConversationState;
	render(ChatQuickActions, { state: chat, peerId: 17 });
}

describe("chat header actions", () => {
	beforeEach(() => {
		vi.clearAllMocks();
		api.preferences.confirmQuickBlock = false;
		api.visible = true;
		api.blockUser.mockReset().mockImplementation(async () => { api.visible = false; });
		api.refresh.mockReset().mockResolvedValue(undefined);
	});
	afterEach(cleanup);
	it("blocks immediately by default and leaves the dialog only after a verified block", async () => {
		renderChat();
		await fireEvent.click(screen.getByRole("button", { name: "Block user" }));
		expect(api.blockUser).toHaveBeenCalledExactlyOnceWith({ profileId: 17 });
		expect(api.remove).toHaveBeenCalledExactlyOnceWith("fixture-chat");
		expect(api.goto).toHaveBeenCalledExactlyOnceWith("/chat");
		expect(screen.queryByRole("alertdialog")).toBeNull();
	});
	it("does not block twice and stays in the conversation if the server refuses", async () => {
		let rejectPromise: (error: Error) => void = () => {};
		api.blockUser.mockReturnValueOnce(new Promise((_, reject) => { rejectPromise = reject; }));
		renderChat();
		const trigger = screen.getByRole("button", { name: "Block user" });
		await fireEvent.click(trigger);
		await fireEvent.click(trigger);
		expect(api.blockUser).toHaveBeenCalledOnce();
		rejectPromise(new Error("Rejected"));
		await vi.waitFor(() => expect(api.showFailure).toHaveBeenCalledOnce());
		expect(api.goto).not.toHaveBeenCalled();
		expect(api.remove).not.toHaveBeenCalled();
	});
	it("honors the confirmation toggle and does not block on Cancel", async () => {
		api.preferences.confirmQuickBlock = true;
		renderChat();
		await fireEvent.click(screen.getByRole("button", { name: "Block user" }));
		const dialog = await screen.findByRole("alertdialog");
		expect(api.blockUser).not.toHaveBeenCalled();
		await fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
		expect(api.blockUser).not.toHaveBeenCalled();
	});
	it("shows only ordinary photos after verifying the conversation", async () => {
		renderChat();
		await fireEvent.click(screen.getByRole("button", { name: "Attachments" }));
		const dialog = await screen.findByRole("dialog", { name: "Attachments" });
		expect(api.refresh).toHaveBeenCalledOnce();
		expect(await within(dialog).findAllByRole("button", { name: "Photo" })).toHaveLength(2);
		expect(api.blockUser).not.toHaveBeenCalled();
	});
});
