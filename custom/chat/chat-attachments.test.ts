import { describe, expect, it } from "vitest";
import { directChatPhotos } from "./chat-attachments.ts";

const scope = { ownId: 3, peerId: 4, chatId: "chat-fixture" };
const message = (messageId: string, more: Record<string, unknown> = {}) => ({
	messageId, type: "Image", senderId: scope.peerId, conversationId: scope.chatId,
	unsent: false, status: "sent" as const, ...more,
});
const ids = (items: ReturnType<typeof message>[]) =>
	directChatPhotos(items, scope).map(({ messageId }) => messageId);

describe("direct chat photos", () => {
	it("only includes ordinary sent images in this conversation, from either participant", () => {
		expect(ids([
			message("incoming"), message("outgoing", { senderId: scope.ownId }),
			message("other-chat", { conversationId: "different" }),
			message("other-sender", { senderId: 7 }),
			message("pending", { status: "pending" }), message("failed", { status: "error" }),
			message("unknown-status", { status: undefined }),
		])).toEqual(["incoming", "outgoing"]);
	});

	it("never flattens albums, ephemeral photos, videos or quoted image content", () => {
		const types = ["Album", "ExpiringAlbum", "ExpiringAlbumV2", "AlbumContentReply",
			"AlbumContentReaction", "ExpiringImage", "ProfilePhotoReply", "Video", "Giphy", "Text"];
		expect(ids(types.map((type) => message(type, { type, body: { url: "unused" },
			replyToMessage: message("nested") })))).toEqual([]);
	});

	it("does not retain a stale image behind a retraction or duplicate page", () => {
		expect(ids([
			message("revoked"), message("live"), message("live"),
			message("revoked", { type: "Unsent", unsent: true }),
			message("already-unsent", { unsent: true }),
			message("conflicting-tombstone"),
			message("conflicting-tombstone", { type: "Unsent", conversationId: "another-chat" }),
		])).toEqual(["live", "conflicting-tombstone"]);
	});
});
