import type { ImageMessage } from "#lib/model/messaging/messages.ts";

type HistoryItem = {
	type: string;
	status?: "sent" | "pending" | "error";
	unsent: boolean;
	messageId: string;
	conversationId: string;
	senderId: number;
};

export function directChatPhotos<T extends HistoryItem>(
	messages: readonly T[],
	{ chatId, ownId, peerId }: { chatId: string; ownId: number; peerId: number },
): (T & ImageMessage)[] {
	const revoked = new Set(
		messages.filter((m) => m.conversationId === chatId && (m.unsent || m.type === "Unsent"))
			.map((m) => m.messageId),
	);
	const seen = new Set<string>();
	return messages.filter((m): m is T & ImageMessage => {
		if (m.type !== "Image" || m.status !== "sent" || m.conversationId !== chatId ||
			(m.senderId !== ownId && m.senderId !== peerId) ||
			revoked.has(m.messageId) || seen.has(m.messageId)) return false;
		seen.add(m.messageId);
		return true;
	});
}
