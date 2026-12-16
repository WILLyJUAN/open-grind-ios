import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/svelte";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { argentine, plan } from "./rioplatense.ts";
import { translatorFor } from "./chat-translation.svelte.ts";
import TranslationFixture from "./TranslationFixture.svelte";

const { invoke, error } = vi.hoisted(() => ({ invoke: vi.fn(), error: vi.fn() }));
vi.mock("@tauri-apps/api/core", () => ({ invoke }));
vi.mock("svelte-sonner", () => ({ toast: { info: vi.fn(), error } }));
vi.mock("#lib/i18n/index.ts", () => ({ getLocale: () => "ru" }));
vi.mock("#lib/platform/os.ts", () => ({ currentPlatform: () => "ios" }));
vi.mock("#lib/util/observe-intersection.ts", () => ({
	observeIntersection: (_: unknown, args: { handle: () => void }) => {
		args.handle();
		return { destroy: vi.fn() };
	},
}));

beforeEach(() => { vi.resetAllMocks(); localStorage.clear(); });
afterEach(cleanup);

function enabled() {
	const chat = translatorFor(1, "chat")!;
	chat.toggle();
	return chat;
}

describe("Argentine chat", () => {
	it.each([
		["q onda bb, tns lugar?", "Как дела, красавчик? Можешь принять у себя?"],
		["¿D dnd sos?", "Ты откуда, из какого района?"],
		["q hcs?", "Чем занимаешься?"],
		["q onda bb tns lugar?", "Как дела, красавчик? Можешь принять у себя?"],
		["tns lugar hoy?", "Можешь сегодня принять у себя?"],
		["che q haces?", "Слушай! Чем занимаешься?"],
		["soy act y vos?", "Я актив, а ты?"],
		["q onda bb 😘", "Как дела, красавчик? 😘"],
		["s/lugar", "Не могу принять у себя"],
		["No tngo lgr", "Не могу принять у себя"],
		["SIN FORRO NO", "Без презерватива не согласен"],
		["NPNC", "Без фото не общаюсь"],
		["vers act", "Универсал, чаще актив"],
		["te copa?", "Ты за?"],
		["sos pas?", "Ты пассив?"],
		["no quiero", "Не хочу"],
		["bb", "BB — «малыш» или «без презерватива», зависит от контекста"],
	])("resolves %s locally", async (input, result) => {
		expect(await enabled().translate(input)).toBe(result);
		expect(invoke).not.toHaveBeenCalled();
	});
	it("disambiguates complete phrases and preserves links", () => {
		expect(plan("mi lugar de trabajo", false)).toEqual([{ apple: "mi lugar de trabajo" }]);
		expect(plan("no soy activo", false)).toEqual([{ literal: "Я не актив" }]);
		expect(plan("no soy activo en redes", false)).toEqual([{ apple: "no soy activo en redes" }]);
		expect(plan("tmb https://test.xyz/q?x=1 @tmb", false)).toEqual([{ apple: "también https://test.xyz/q?x=1 @tmb" }]);
		expect(argentine("¿Tú quieres venir conmigo? Tu nombre, @quieres")).toBe("¿Vos querés venir conmigo? Tu nombre, @quieres");
	});
	it("keeps only the switch per conversation and account", async () => {
		const chat = enabled();
		expect(translatorFor(1, "chat")?.enabled).toBe(true);
		expect(translatorFor(2, "chat")?.enabled).toBe(false);
		expect(translatorFor(1, "another")?.enabled).toBe(false);
		expect(await chat.translate("Привет 😉")).toBeNull();
		expect(await chat.translate("🔥")).toBeNull();
		chat.toggle();
		expect(await chat.translate("hola")).toBeNull();
		expect(localStorage.length).toBe(0);
		expect(invoke).not.toHaveBeenCalled();
	});
	it("mixes Apple with local phrases and applies voseo only to the Spanish result", async () => {
		const chat = enabled();
		invoke.mockResolvedValueOnce(["¿Tú quieres ir a bailar?", "Avísame mañana."]);
		expect(await chat.translate("Ты хочешь пойти потанцевать? Спасибо! Сообщи завтра.", true))
			.toBe("¿Vos querés ir a bailar? Gracias! Avisame mañana.");
		expect(invoke).toHaveBeenCalledExactlyOnceWith("translate_chat", {
			texts: ["Ты хочешь пойти потанцевать?", "Сообщи завтра."], reverse: true,
		});
	});
	it("batches in order, coalesces duplicates and leaves no messages on disk", async () => {
		const chat = enabled();
		invoke.mockResolvedValueOnce(["один", "два"]);
		const results = await Promise.all(["uno", "dos", "uno"].map(t => chat.translate(t)));
		expect(results).toEqual(["один", "два", "один"]);
		expect(invoke).toHaveBeenCalledExactlyOnceWith("translate_chat", { texts: ["uno", "dos"], reverse: false });
		expect(localStorage.length).toBe(1);
	});
	it("ignores old responses and pauses after a failed download until toggled", async () => {
		const chat = enabled();
		invoke.mockResolvedValueOnce(["старый"]);
		const pending = chat.translate("viejo");
		await Promise.resolve();
		chat.toggle();
		chat.toggle();
		expect(await pending).toBeNull();
		invoke.mockRejectedValueOnce("unavailable");
		expect(await chat.translate("otro")).toBeNull();
		expect(await chat.translate("siguiente")).toBeNull();
		expect(error).toHaveBeenCalledTimes(1);
		expect(invoke).toHaveBeenCalledTimes(2);
		expect(await chat.translate("hola")).toBe("Привет");
	});
	it("shows translation below the original, translates the draft, and restores it", async () => {
		render(TranslationFixture, { chat: translatorFor(1, "test")! });
		const toggle = screen.getByRole("switch");
		expect(toggle.getAttribute("aria-checked")).toBe("false");
		await fireEvent.click(toggle);
		await screen.findByText("Как дела, красавчик? Можешь принять у себя?");
		const draft = screen.getByRole<HTMLTextAreaElement>("textbox");
		await fireEvent.input(draft, { target: { value: "Хочешь встретиться сегодня?" } });
		const button = screen.getByRole("button");
		expect(button.getAttribute("type")).toBe("button");
		await fireEvent.click(button);
		await waitFor(() => expect(draft.value).toBe("¿Te pinta vernos hoy?"));
		await fireEvent.click(screen.getByText("Вернуть оригинал"));
		expect(draft.value).toBe("Хочешь встретиться сегодня?");
		await fireEvent.click(toggle);
		expect(screen.queryByText(/Можешь принять/)).toBeNull();
		expect(screen.queryByRole("button")).toBeNull();
	});
	it("uses Apple for free text but never overwrites subsequent edits", async () => {
		const chat = enabled();
		const delayed = Promise.withResolvers<string[]>();
		invoke.mockReturnValueOnce(delayed.promise);
		render(TranslationFixture, { chat });
		const draft = screen.getByRole<HTMLTextAreaElement>("textbox");
		await fireEvent.input(draft, { target: { value: "Ты хочешь завтра в кино?" } });
		await fireEvent.click(screen.getByRole("button"));
		expect(invoke).toHaveBeenCalledExactlyOnceWith("translate_chat", {
			texts: ["Ты хочешь завтра в кино?"], reverse: true,
		});
		await fireEvent.input(draft, { target: { value: "Поменял планы" } });
		delayed.resolve(["¿Quieres ir al cine mañana?"]);
		await delayed.promise;
		await new Promise(resolve => setTimeout(resolve, 0));
		expect(draft.value).toBe("Поменял планы");
	});
});
