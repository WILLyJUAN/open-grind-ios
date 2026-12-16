// Only the current utterance is passed to Translation. Derive small local hints
// from the nearest preceding texts, independently of scroll/render order.
export type Source = "ru" | "en" | "es" | "auto";
type Row = { messageId: string; type: string; unsent?: boolean; body?: unknown; status?: string };
export function preceding(rows: readonly Row[], messageId?: string): string[] {
	// ConversationState stores its newest message first.
	const index = messageId === undefined ? -1 : rows.findIndex(row => row.messageId === messageId);
	if (messageId !== undefined && index < 0) return [];
	const result: string[] = [];
	for (let i = index + 1; i < rows.length && i <= index + 8 && result.length < 4; i++) {
		const row = rows[i]!;
		if (row.unsent || row.type !== "Text" || (row.status && row.status !== "sent")) continue;
		const body = row.body as { text?: unknown } | null;
		if (typeof body?.text === "string") result.push(body.text.slice(0, 350));
	}
	return result;
}

const english = new Set(("i i'm im i've i'll u ur you you're we your yours the this that with it my his she he us and of " +
	"are is do does did have has was were where why when how what who want wanna would can could should like " +
	"hey hello hi here there from please thanks thank tonight now today later tomorrow yesterday nice good great hard " +
	"hot looking send show meet host come over yes sure nope don't dont not never fuck fucking breeding breed " +
	"cock dick balls suck sucking bottom top ready free fun into handsome cute busy").split(" "));
const spanish = new Set(("uno dos tres soy sos estoy esta estas tengo tenes quiero queres que donde como cuando ahora hoy ayer " +
	"manana hola por para tambien lugar laburo muy bien este esta eso ese esa esto el los las una con sin del de en te tu mi " +
	"vos le lo vivo gusta podes puedo hacer ver vamos hay si pasivo activo versatil chota pija huevo huevos bulto ceba " +
	"dedear dedeo garchar q tns dnd xq tmb haces hcs qhs como bn aca tambien estas").split(" "));
const protectedText = /(?:https?:\/\/|www\.)\S+|[\w.+-]+@[\w.-]+|[@#][\p{L}\d_.]+/giu;

function signals(text: string): Source {
	const plain = text.toLowerCase().replace(protectedText, "");
	if (/[¿¡ñáéíóúü]/u.test(plain)) return "es";
	let score = 0;
	for (const word of plain.match(/[a-z]+(?:'[a-z]+)?/g) ?? []) {
		if (english.has(word)) score++;
		if (spanish.has(word)) score--;
	}
	return score > 0 ? "en" : score < 0 ? "es" : "auto";
}

export function language(text: string, history: readonly string[]): Source {
	const detected = signals(text);
	if (detected !== "auto") return detected;
	// Short replies are the least reliable input for automatic detection.
	if (text.trim().split(/\s+/).length <= 3) {
		for (const previous of history) {
			const hint = signals(previous);
			if (hint !== "auto") return hint;
		}
	}
	return "auto";
}

export function intimateContext(history: readonly string[]) {
	return history.some(s => /\b(?:sex[o]?|oral|pija|chota|culo|cock|dick|breed|fuck|condom|forro|preservativo|bareback|69|a pelo)\b|секс|презерватив|минет/iu.test(s));
}

// Work on complete words. Never rewrite the content of a URL or username.
export function inProse(text: string, change: (plain: string) => string): string {
	let output = "", start = 0;
	for (const match of text.matchAll(protectedText)) {
		output += change(text.slice(start, match.index)) + match[0];
		start = match.index! + match[0].length;
	}
	return output + change(text.slice(start));
}

const forms = new Map(Object.entries({
	писька: "пенис", письку: "пенис", письки: "пениса", письке: "пенисе", писькой: "пенисом", пиською: "пенисом",
	писю: "пенис", писюн: "пенис", писюна: "пениса", писюном: "пенисом", пиписька: "пенис", пипиську: "пенис",
	хуй: "пенис", хуя: "пениса", хуем: "пенисом", хую: "пенису", хер: "пенис",
}));
const male = new Map(Object.entries({
	моя: "мой", мою: "мой", твоя: "твой", твою: "твой", свою: "свой", своя: "свой",
	моей: "моего", твоей: "твоего", своей: "своего", ее: "ее",
	большая: "большой", большую: "большой", красивая: "красивый", красивую: "красивый",
}));
const noun = /^(?:письк(?:а|у|и|е|ой|ою)|пиписьк[ау]|писю|писюн(?:а|ом)?|ху[йяю]|хуем|хер|член(?:а|у|ом|е)?|пенис(?:а|у|ом|е)?)$/iu;

export function normalizeRussian(text: string): string {
	return inProse(text, plain => plain.replace(/[\p{L}\p{M}\d_]+/gu, (word: string, at: number) => {
		const norm = word.toLowerCase().replace(/ё/g, "е");
		// Avoid interpreting an idiomatic expletive as anatomy.
		if (/^(?:хуя|хуй|хер)$/.test(norm) && /(?:^|\s)(?:ни|на|какого|какой|иди)\s+$/iu.test(plain.slice(0, at))) return word;
		const next = plain.slice(at + word.length).match(/^\s+([\p{L}]+)/u)?.[1]?.toLowerCase();
		if (next && forms.has(next) && male.has(norm)) {
			if (next.endsWith("ой") || next.endsWith("ою")) return norm.replace(/ей$/, "им");
			if (next.endsWith("ке")) return norm.replace(/ей$/, "ем");
			return male.get(norm)!;
		}
		return forms.get(norm) ?? word;
	}));
}

export function localNoun(word: string): string | undefined {
	if (!noun.test(word)) return;
	return /^(?:письк|пиписьк|писю)/u.test(word) ? "pito" : word.startsWith("пенис") ? "pene" : "pija";
}

export function draftPhrase(line: string): string | undefined {
	const m = line.match(/^(?:(покажи(?: мне)?|покажешь(?: мне)?|можешь показать(?: мне)?|хочу (?:посмотреть на|увидеть)|я хочу (?:посмотреть на|увидеть)|можно увидеть|дай посмотреть на|хочешь увидеть|хочешь посмотреть на|пришли фото|скинь фото|мне нравится|не показывай(?: мне)?) )?(?:(свой|свою|твой|твою|мой|мою|твоя|моя|твоей|твоего|своей|своего) )?([а-я]+)$/u);
	if (!m) return;
	const term = localNoun(m[3]!);
	if (!term) return;
	const verb = m[1] ?? "";
	const mine = m[2]?.startsWith("мо") || (m[2]?.startsWith("сво") && /^(?:я )?хочу/.test(verb));
	const article = term === "pija" ? "la" : "el";
	const object = (mine ? "mi" : m[2] ? "tu" : article) + " " + term;
	if (!verb) return m[2] ? object : term;
	if (verb.startsWith("покажи")) return "Mostrame " + object;
	if (verb.startsWith("покажешь") || verb.startsWith("можешь показать")) return "¿Me mostrás " + object + "?";
	if (verb.startsWith("не показывай")) return "No me muestres " + object;
	if (verb.startsWith("хочешь")) return "¿Querés ver " + object + "?";
	if (verb.startsWith("можно")) return "¿Puedo ver " + object + "?";
	if (verb === "мне нравится") return "Me gusta " + object;
	if (verb.endsWith("фото")) return "Mandame una foto " + (object === "el " + term ? "del " + term : "de " + object);
	return "Quiero ver " + object;
}

export function localizeNouns(spanish: string, original: string): string {
	const words = original.toLowerCase().replace(/ё/g, "е").replace(protectedText, "").match(/[\p{L}\d_]+/gu) ?? [];
	const slang = words.find(word => forms.has(word));
	if (!slang && !words.some(word => word.startsWith("член") && noun.test(word))) return spanish;
	const term = slang ? localNoun(slang) : "pija";
	if (!term) return spanish;
	return inProse(spanish, s => {
		// Only adjust an actual anatomical translation. Never turn a letter
		// or a club member into slang by replacing "carta" or "miembro".
		if (term === "pija") s = s.replace(/\b(del|al|el|un|este|ese) (?=pene\b)/gi, (_, det: string) =>
			({ del: "de la", al: "a la", el: "la", un: "una", este: "esta", ese: "esa" } as Record<string,string>)[det.toLowerCase()]!);
		return s.replace(/\bpene\b/gi, term);
	});
}
