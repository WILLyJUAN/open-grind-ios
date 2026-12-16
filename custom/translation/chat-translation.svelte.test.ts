import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/svelte";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { language, preceding } from "./chat-language.ts";
import { argentine, plan } from "./rioplatense.ts";
import { translatorFor, translationLabels } from "./chat-translation.svelte.ts";
import { adaptationCases, anchorCases } from "./rioplatense-v2.cases.ts";
import { chatChunks, contextualIncoming, keepsSourceAnchors, keepsSpanishMeaningMarkers } from "./rioplatense-v2.ts";
import { correctionKey, saveCorrection, readCorrections, findCorrection } from "./correction-memory.ts";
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
	it.each([
		["письку", "pito"],
		["Письмо", "carta"],
		["Член клуба", "miembro del club"],
		["Покажи мне свою письку", "Mostrame tu pito"],
		["покажешь свой член?", "¿Me mostrás tu pija?"],
		["Не показывай мне свой член", "No me muestres tu pija"],
		["Я скорее пассив", "Soy más pasivo"],
		["Как насчёт завтра?", "¿Te pinta mañana?"],
		["Хочу увидеть твою письку 😘", "Quiero ver tu pito 😘"],
	])("uses local Spanish for %s", async (input, result) => {
		expect(await enabled().translate(input, true)).toBe(result);
		expect(invoke).not.toHaveBeenCalled();
	});
	it.each([
		["¿Tu bulto huele rico?", "У тебя там приятно пахнет?"],
		["me re ceba el 69", "Меня очень заводит поза 69"],
		["me excita el 69 con olor a sudor", "Меня заводит поза 69, когда пахнет потом"],
		["no me ceba un 69", "Меня не заводит поза 69"],
		["¿Puedo chuparte un poco la chota?", "Можно немного пососать у тебя?"],
		["¿Te puedo dedear?", "Можно поласкать тебя пальцами?"],
		["I wanna fuck you hard", "Хочу жёстко трахнуть тебя"],
		["breed me", "Кончи в меня"],
		["don't breed me", "Не кончай в меня"],
		["don’t fuck me", "Не трахай меня"],
		["soy más pas", "Я скорее пассив"],
		["a pelo?", "Без презерватива?"],
	])("interprets idioms in %s", async (input, result) => {
		expect(await enabled().translate(input)).toBe(result);
		expect(invoke).not.toHaveBeenCalled();
	});
	it("normalizes inflections inside a new sentence and restores local tone", async () => {
		const chat = enabled();
		invoke.mockResolvedValueOnce(["¿Puedes enseñarme tu pene mañana?"]);
		expect(await chat.translate("Можешь показать мне свою письку завтра?", true))
			.toBe("¿Podés enseñarme tu pito mañana?");
		expect(invoke).toHaveBeenCalledExactlyOnceWith("translate_chat", {
			source: "ru", texts: ["Можешь показать мне свой пенис завтра?"],
		});
		expect(plan("С твоей писькой всё в порядке?", true)).toEqual([{ apple: "С твоим пенисом всё в порядке?" }]);
		expect(plan("Письмо для члена клуба", true)).toEqual([{ apple: "Письмо для члена клуба" }]);
		expect(argentine("Una carta para el miembro del club", "Письмо для члена клуба")).toBe("Una carta para el miembro del club");
		expect(argentine("¿Tú quieres venir conmigo? Es para ti. Muéstrame.", "")).toBe("¿Vos querés venir conmigo? Es para vos. Mostrame.");
	});
	it("preserves ordinary meanings and usernames", () => {
		expect(plan("el bulto del viaje", false)).toEqual([{ apple: "el bulto del viaje" }]);
		expect(plan("me ceba un mate", false)).toEqual([{ apple: "me ceba un mate" }]);
		expect(plan("breeding dogs", false)).toEqual([{ apple: "breeding dogs" }]);
		expect(plan("письмо @письку https://example.org/писька", true)).toEqual([{ apple: "письмо @письку https://example.org/писька" }]);
		expect(plan("Hoy me re ceba esta música", false)).toEqual([{ apple: "Hoy me gusta mucho esta música" }]);
	});
	it("keeps the order when the language changes in a single bubble", async () => {
		invoke.mockResolvedValueOnce(["Можешь позвонить?"]).mockResolvedValueOnce(["Я в пути."]);
		expect(await enabled().translate("Can u call? Estoy en camino ahora.")).toBe("Можешь позвонить? Я в пути.");
		expect(invoke.mock.calls.map(call => call[1].source)).toEqual(["en", "es"]);
	});
	it("separates input languages and leaves the other queue running after a refusal", async () => {
		const chat = enabled();
		invoke.mockRejectedValueOnce("unavailable").mockResolvedValueOnce(["Я живу в Росарио"]);
		expect(await Promise.all(["Can u call later?", "Vivo en Rosario"].map(t => chat.translate(t))))
			.toEqual([null, "Я живу в Росарио"]);
		expect(invoke.mock.calls).toEqual([
			["translate_chat", { source: "en", texts: ["Can you call later?"] }],
			["translate_chat", { source: "es", texts: ["Vivo en Rosario"] }],
		]);
		expect(language("Mystery", [])).toBe("auto");
		expect(language("Cool", ["see you soon"])).toBe("en");
		expect(language("¿Qué proponés?", ["see you soon"])).toBe("es");
	});
	it("uses only preceding sent text from this conversation and does not send history to Apple", async () => {
		const row = (messageId: string, text: string) => ({ messageId, type: "Text", body: { text } });
		const rows = [
			row("6", "hola"), row("5", "bb"), { ...row("4", "hola"), unsent: true },
			{ ...row("3", "hola"), status: "pending" }, { ...row("2", "hola"), type: "Image" },
			row("1", "Do you have condoms?"),
		];
		expect(preceding(rows, "5")).toEqual(["Do you have condoms?"]);
		expect(preceding(rows, "missing")).toEqual([]);
		const chat = translatorFor(3, "room", () => rows)!;
		chat.toggle();
		expect(await chat.translate("bb", false, "5")).toBe("BB — без презерватива");
		expect(await chat.translate("bb", false, "1")).toContain("зависит от контекста");
		expect(plan("bb", false, ["Hola"])).toEqual([{ literal: "Малыш" }]);
		invoke.mockResolvedValueOnce(["Отлично"]);
		await chat.translate("Awesome", false, "5");
		expect(invoke).toHaveBeenCalledExactlyOnceWith("translate_chat", { source: "en", texts: ["Awesome"] });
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
			texts: ["Ты хочешь пойти потанцевать?", "Сообщи завтра."], source: "ru",
		});
	});
	it("batches in order, coalesces duplicates and leaves no messages on disk", async () => {
		const chat = enabled();
		invoke.mockResolvedValueOnce(["один", "два"]);
		const results = await Promise.all(["uno", "dos", "uno"].map(t => chat.translate(t)));
		expect(results).toEqual(["один", "два", "один"]);
		expect(invoke).toHaveBeenCalledExactlyOnceWith("translate_chat", { texts: ["uno", "dos"], source: "es" });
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
	it("replaces the incoming original until tapped, translates the draft, and restores it", async () => {
		render(TranslationFixture, { chat: translatorFor(1, "test")! });
		const toggle = screen.getByRole("switch", { name: /Автоперевод ES/ });
		expect(toggle.getAttribute("aria-checked")).toBe("false");
		await fireEvent.click(toggle);
		const translated = await screen.findByText("Как дела, красавчик? Можешь принять у себя?");
		expect(screen.queryByText("q onda bb, tns lugar?")).toBeNull();
		await fireEvent.click(translated);
		expect(screen.queryByText("Как дела, красавчик? Можешь принять у себя?")).toBeNull();
		await fireEvent.click(screen.getByText("q onda bb, tns lugar?"));
		await screen.findByText("Как дела, красавчик? Можешь принять у себя?");
		const draft = screen.getByRole<HTMLTextAreaElement>("textbox");
		await fireEvent.input(draft, { target: { value: "Хочешь встретиться сегодня?" } });
		const button = screen.getByRole("button", { name: "Перевести на 🇦🇷" });
		expect(button.getAttribute("type")).toBe("button");
		await fireEvent.click(button);
		await waitFor(() => expect(draft.value).toBe("¿Te pinta vernos hoy?"));
		await fireEvent.click(screen.getByText("Вернуть оригинал"));
		expect(draft.value).toBe("Хочешь встретиться сегодня?");
		await fireEvent.click(toggle);
		expect(screen.queryByText(/Можешь принять/)).toBeNull();
		expect(screen.queryByRole("button", { name: "Перевести на 🇦🇷" })).toBeNull();
		expect(screen.getByText("q onda bb, tns lugar?")).toBeTruthy();
	});
	it("auto-send is independent, opt-in, and persisted per chat", async () => {
		const chat = translatorFor(1, "test")!;
		render(TranslationFixture, { chat });
		const mode = screen.getByRole("switch", { name: "Автоотправка на испанском" });
		expect(mode.getAttribute("aria-checked")).toBe("false");
		expect(await chat.prepareOutgoing("Спасибо!")).toBe("Спасибо!");
		await fireEvent.click(mode);
		expect(mode.getAttribute("aria-checked")).toBe("true");
		expect(chat.enabled).toBe(false);
		expect(await chat.prepareOutgoing("Спасибо!")).toBe("Gracias");
		expect(await chat.prepareOutgoing("Hola!")).toBe("Hola!");
		expect(await chat.prepareOutgoing("https://example.org/тест")).toBe("https://example.org/тест");
		expect(translatorFor(1, "test")?.autoSend).toBe(true);
		expect(translatorFor(1, "another")?.autoSend).toBe(false);
		expect(translatorFor(2, "test")?.autoSend).toBe(false);
		await fireEvent.click(mode);
		expect(await chat.prepareOutgoing("Спасибо!")).toBe("Спасибо!");
	});
	it("does not send the original when auto-translation fails", async () => {
		const chat = translatorFor(1, "test")!;
		chat.toggleAutoSend();
		invoke.mockRejectedValueOnce("unavailable");
		expect(await chat.prepareOutgoing("Ты хочешь завтра в кино?")).toBeNull();
	});
	it("ignores an auto-send result when its mode was changed during translation", async () => {
		const chat = translatorFor(1, "test")!;
		chat.toggleAutoSend();
		const delayed = Promise.withResolvers<string[]>();
		invoke.mockReturnValueOnce(delayed.promise);
		const pending = chat.prepareOutgoing("Ты хочешь завтра в кино?");
		chat.toggleAutoSend();
		chat.toggleAutoSend();
		delayed.resolve(["¿Quieres ir al cine mañana?"]);
		expect(await pending).toBeNull();
	});
	it("uses Apple for free text but never overwrites subsequent edits", async () => {
		const chat = enabled();
		const delayed = Promise.withResolvers<string[]>();
		invoke.mockReturnValueOnce(delayed.promise);
		render(TranslationFixture, { chat });
		const draft = screen.getByRole<HTMLTextAreaElement>("textbox");
		await fireEvent.input(draft, { target: { value: "Ты хочешь завтра в кино?" } });
		await fireEvent.click(screen.getByRole("button", { name: "Перевести на 🇦🇷" }));
		expect(invoke).toHaveBeenCalledExactlyOnceWith("translate_chat", {
			texts: ["Ты хочешь завтра в кино?"], source: "ru",
		});
		await fireEvent.input(draft, { target: { value: "Поменял планы" } });
		delayed.resolve(["¿Quieres ir al cine mañana?"]);
		await delayed.promise;
		await new Promise(resolve => setTimeout(resolve, 0));
		expect(draft.value).toBe("Поменял планы");
	});
});

// Rioplatense V2: deterministic adaptation against synthetic Apple outputs;
// the actual native translator must still be evaluated on a real phone.
describe("Rioplatense V2", () => {
	it.each(adaptationCases)("adapts %s without inventing tone", (source, apple, expected) => {
		expect(argentine(apple, source)).toBe(expected);
	});
	it.each(anchorCases)("retains protected content in %s", (source, apple, anchor) => {
		const output = argentine(apple, source);
		expect(output.endsWith(anchor)).toBe(true);
		expect(keepsSpanishMeaningMarkers(apple, output)).toBe(true);
		expect(keepsSourceAnchors(source, output)).toBe(true);
	});
	it("keeps an unknown Russian sentence together across commas", () => {
		expect(plan("Да, я бы хотел поговорить с тобой", true))
			.toEqual([{ apple: "Да, я бы хотел поговорить с тобой" }]);
		expect(chatChunks('Смотри "https://test.example/a?x=1", @usuario, в 12:30.', true))
			.toEqual(['Смотри "https://test.example/a?x=1", @usuario, в 12:30', ".", ""]);
	});
	it("does not turn nouns into verbs, change formal register or modify quoted content", () => {
		expect(argentine("Las muestras de sales minerales son caras.", "Образцы минеральных солей дорогие"))
			.toBe("Las muestras de sales minerales son caras.");
		expect(argentine('Dijo "Tú tienes que venir" y tú sabes.', "Он сказал, что ты знаешь"))
			.toBe('Dijo "Tú tienes que venir" y vos sabés.');
		expect(argentine("¿Usted quiere venir?", "Вы хотите приехать?"))
			.toBe("¿Usted quiere venir?");
	});
	it("local incoming context is used only for an applicable previous message", () => {
		expect(contextualIncoming("a ver yo", ["Vamos a comprobar mi traductor"])).toBe("Дай я попробую");
		expect(contextualIncoming("a ver yo", ["¿Qué hacés?"])).toBeUndefined();
		expect(contextualIncoming("no se ve natural", ["Te mandé una foto"])).toBeUndefined();
	});
	it("blocks automatic dispatch if an external anchor disappears", async () => {
		const chat = enabled();
		chat.toggleAutoSend();
		invoke.mockResolvedValueOnce(["Te espero a las 15:00."]);
		expect(await chat.prepareOutgoing("Я жду тебя в 15:30.")).toBeNull();
		expect(error).toHaveBeenCalledWith(translationLabels().anchorMismatch);
		expect(keepsSpanishMeaningMarkers("No voy.", "Voy.")).toBe(false);
		expect(keepsSourceAnchors("Привет 🇦🇷", "Hola")).toBe(false);
	});
	it("only remembers an explicitly saved complete correction for the same account/chat and original", async () => {
		const chat = enabled();
		expect(chat.rememberCorrection("Я скоро приду", "Ya llego")).toBe(true);
		expect(chat.correctionCount).toBe(1);
		expect(await chat.translate("Я скоро приду", true)).toBe("Ya llego");
		expect(invoke).not.toHaveBeenCalled();
		const other = translatorFor(2, "chat")!;
		other.toggle();
		invoke.mockResolvedValueOnce(["Llegaré pronto."]);
		expect(await other.translate("Я скоро приду", true)).toBe("Llegaré pronto.");
		expect(chat.rememberCorrection("Я приду в 12:30", "Voy a las 13:30")).toBe(false);
		expect(chat.forgetCorrections()).toBe(true);
		expect(chat.correctionCount).toBe(0);
	});
	it("saves an edited draft only after the user taps remember", async () => {
		const chat = enabled();
		render(TranslationFixture, { chat });
		const draft = screen.getByRole<HTMLTextAreaElement>("textbox");
		await fireEvent.input(draft, { target: { value: "Хочешь встретиться сегодня?" } });
		await fireEvent.click(screen.getByRole("button", { name: "Перевести на 🇦🇷" }));
		await waitFor(() => expect(draft.value).toBe("¿Te pinta vernos hoy?"));
		await fireEvent.input(draft, { target: { value: "¿Nos vemos hoy?" } });
		expect(chat.correctionCount).toBe(0);
		await fireEvent.click(screen.getByRole("button", { name: "Запомнить исправленный перевод" }));
		expect(chat.correctionCount).toBe(1);
		expect(await chat.translate("Хочешь встретиться сегодня?", true)).toBe("¿Nos vemos hoy?");
	});
	it("expires preferences and caps local storage", () => {
		const key = correctionKey("1:chat");
		const now = Date.now();
		expect(saveCorrection(localStorage, key, "Приду", "Voy", now)).toBe(true);
		expect(findCorrection(localStorage, key, "Приду", now + 91 * 86400000)).toBeUndefined();
		expect(findCorrection(localStorage, key, "Я приду", now)).toBeUndefined();
		for (let i = 0; i < 60; i++) expect(saveCorrection(localStorage, key, "Номер " + i, "Número " + i, now + i + 1)).toBe(true);
		expect(readCorrections(localStorage, key, now + 61)).toHaveLength(50);
	});
});
