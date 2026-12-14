// @vitest-environment jsdom
import { expect, it, vi } from "vitest";
import { startMessageNotices } from "./message-notices.ts";
const mock = vi.hoisted(() => ({ toast: vi.fn(), on: vi.fn() }));
vi.mock("svelte-sonner", () => ({ toast: { info: mock.toast } }));
vi.mock("$app/navigation", () => ({ goto: vi.fn() }));
vi.mock("#lib/api/current-session.ts", () => ({ signedInProfileIdSnapshot: () => 42 }));
vi.mock("#lib/ws.svelte.ts", () => ({ ws: { on: mock.on }, chatV1MessageSentEventSchema: {} }));
it("only announces fresh incoming messages outside their chat", () => {
 let emit: (ev: { payload: Record<string, unknown> }) => void = () => {};
 mock.on.mockImplementation((_type, _schema, fn) => { emit = fn; return Promise.resolve(() => {}); });
 const visibility = vi.spyOn(document, "visibilityState", "get").mockReturnValue("visible");
 const stop = startMessageNotices();
 try {
  const event = (patch: Record<string, unknown> = {}) => emit({ payload: {
   conversationId: "42:7", senderId: 7, type: "Text", reactions: [], timestamp: Date.now(), messageId: "a", ...patch,
  } });
  event({ senderId: 42 });
  event({ reactions: [{ profileId: 42, reactionType: 1 }] });
  event({ type: "AlbumContentReaction" });
  event({ timestamp: Date.now() - 60000 });
  history.replaceState({}, "", "/chat/42:7");
  event();
  expect(mock.toast).not.toHaveBeenCalled();
  history.replaceState({}, "", "/");
  event({ messageId: "b" });
  event({ messageId: "b" });
  expect(mock.toast).toHaveBeenCalledOnce();
 } finally { stop(); visibility.mockRestore(); history.replaceState({}, "", "/"); }
});
