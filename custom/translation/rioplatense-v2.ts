// Conservative, dependency-free Spanish adaptation. Apple Translation still
// does the translation. Rules may only rewrite a narrow, source-confirmed
// construction; no network, generative model, or guessed dialogue.
const links = /(?:https?:\/\/|www\.)[^\s<>"«»“”]+|[\w.+-]+@[\w.-]+\.[\w-]+|[@#][\p{L}\d_.]+/gu;
const numbers = /\d+(?:[.,:/-]\d+)*/gu;
const emoji = /(?:\p{Regional_Indicator}{2}|[0-9#*]\uFE0F?\u20E3|\p{Extended_Pictographic}[\p{Extended_Pictographic}\p{Emoji_Modifier}\uFE0F\u200D]*)/gu;
const protectedSpans = /(?:https?:\/\/|www\.)[^\s<>"«»“”]+|[\w.+-]+@[\w.-]+\.[\w-]+|[@#][\p{L}\d_.]+|«[^»\n]*»|“[^”\n]*”|"[^"\n]*"|\b(?=[A-Za-z0-9_-]*\d)[A-Za-z0-9][A-Za-z0-9_-]*\b/gu;

function same(a: readonly string[], b: readonly string[]) {
	return a.length === b.length && a.every((v, i) => v === b[i]);
}

function list(text: string, pattern: RegExp) {
	return Array.from(text.matchAll(pattern), m => m[0]);
}

/** A loss of a link, handle, number or emoji is never safe for automatic send.
 * This is deliberately strict: manually review a translation when e.g. Apple
 * converts a time or decimal format. It is not a semantic-equivalence proof. */
export function keepsSourceAnchors(before: string, after: string) {
	return same(list(before, links), list(after, links))
		&& same(list(before, numbers), list(after, numbers))
		&& same(list(before, emoji), list(after, emoji));
}

export function keepsSpanishMeaningMarkers(before: string, after: string) {
	const markers = /(?<!\p{L})(?:no|nunca|jamás|tampoco|ni|sin|nadie|nada|ning[uú]n(?:a|o)?)(?!\p{L})/giu;
	// A narrow rule may rewrite "no hay problema" as "sin problema";
	// it cannot remove the only negative marker or add a second one.
	const query = /[?¿]/gu;
	return keepsSourceAnchors(before, after)
		&& same(list(before, protectedSpans), list(after, protectedSpans))
		&& list(before, markers).length === list(after, markers).length
		&& list(before, query).length === list(after, query).length;
}

export function adaptProse(text: string, transform: (part: string) => string) {
	let output = "", cursor = 0;
	for (const match of text.matchAll(protectedSpans)) {
		const at = match.index!;
		output += transform(text.slice(cursor, at)) + match[0];
		cursor = at + match[0].length;
	}
	return output + transform(text.slice(cursor));
}

const normalized = (s: string) => s.toLowerCase().replace(/ё/g, "е").trim();
export function useFormalRegister(original: string, spanish = "") {
	// Russian вы may be plural or polite singular; either way don't force vos.
	return /(?<!\p{L})(?:вы|вам|вас|вами|ваш(?:а|е|и|у|его|ей|ем|их|им|ими)?)(?!\p{L})/iu.test(original)
		|| /(?<!\p{L})(?:usted|ustedes|vosotros|vosotras)(?!\p{L})/iu.test(spanish);
}

type Rule = { source: RegExp; spanish: RegExp; to: string };
// Both the Russian intent and the Apple output must match. There are no
// unconditional substitutions of slang, no new endearments or intensifiers.
const constructions: readonly Rule[] = [
	{ source: /(?:проверим|проверить|посмотрим|посмотреть).{0,35}как.{0,15}работает.{0,35}(?:переводчик|приложени[ея]|программ[ау])/iu,
	  spanish: /\b(?:vamos a (?:comprobar|verificar|ver)|veamos) cómo funciona (mi traductor|el traductor|la aplicación|mi aplicación|el programa)\b/giu, to: "a ver qué tal anda $1" },
	{ source: /(?:буду писать|напишу|попишу|писать буду)\s+(?:всякую |разную )?(?:ерунду|чепуху|глупости|чушь)/iu,
	  spanish: /\b(?:escribiré|voy a escribir) tonterías\b/giu, to: "voy a escribir pavadas" },
	{ source: /(?:буду писать|напишу|писать буду)\s+(?:всякую |разную )?(?:херню|хуйню)/iu,
	  spanish: /\b(?:escribiré|voy a escribir) (?:tonterías|estupideces)\b/giu, to: "voy a escribir boludeces" },
	{ source: /(?:теперь|сейчас).{0,40}(?:без проблем|нет проблем|не проблема|не составит труда).{0,45}(?:писать|написать).{0,20}(?:русск)|(?:теперь|сейчас).{0,40}(?:писать|пишу).{0,20}(?:русск).{0,35}(?:без проблем|нет проблем|не проблема)/iu,
	  spanish: /\bahora no hay problemas? para escribir en ruso\b/giu, to: "ahora puedo escribir en ruso sin drama" },
	{ source: /(?:мы|нам).{0,20}(?:надо|нужно|придется|будет необходимо).{0,25}улучшить/iu,
	  spanish: /\btendremos que mejorarlo\b/giu, to: "vamos a tener que mejorarlo" },
	{ source: /^(?:ну[, ]+|хорошо[, ]+|ладно[, ]+)?(?:тогда |значит[, ]+)?(?:придется|надо будет|нужно будет) (?:это )?улучшить[.! ]*$/iu,
	  spanish: /\b(?:tendremos que|será necesario) mejorarlo\b/giu, to: "habrá que mejorarlo" },
	{ source: /(?<!\p{L})(?:пиши|напиши|напишешь|написать|пишешь)\s+мне(?!\p{L})/iu,
	  spanish: /\b(?:envíame|enviame) un mensaje\b/giu, to: "mandame un mensaje" },
	{ source: /(?:я |мы )?(?:дам|дадим|сообщу|сообщим) знать/iu,
	  spanish: /\bte (?:informaré|avisaré)(?!\p{L})/giu, to: "te voy a avisar" },
	{ source: /(?:как только|сразу как) (?:смогу|будет возможность)/iu,
	  spanish: /\ben cuanto (?:pueda|me sea posible)\b/giu, to: "apenas pueda" },
	{ source: /(?:как только|сразу как) (?:приеду|доберусь|приду)/iu,
	  spanish: /\ben cuanto llegue\b/giu, to: "apenas llegue" },
	{ source: /(?:сейчас|прямо сейчас|в данный момент)/iu,
	  spanish: /\ben este momento\b/giu, to: "ahora" },
	{ source: /(?:не волнуйся|не переживай|не беспокойся)/iu,
	  spanish: /\bno te preocupes\b/giu, to: "no te hagas drama" },
	{ source: /(?:нет проблем|без проблем|никаких проблем)/iu,
	  spanish: /\bno hay ningún problema\b(?=\s*(?:[.,;?!]|$))/giu, to: "no hay ningún drama" },
	{ source: /(?:нет проблем|без проблем|никаких проблем)/iu,
	  spanish: /\bno hay problema\b(?=\s*(?:[.,;?!]|$))/giu, to: "no hay drama" },
	{ source: /(?:нет проблем|без проблем)/iu,
	  spanish: /\bsin problemas?\b(?=\s*(?:[.,;?!]|$))/giu, to: "sin drama" },
	{ source: /(?:давай|хочешь|не хочешь|есть желание).{0,24}(?:встретиться|увидеться)/iu,
	  spanish: /\bquerés (?:reunirte|quedar) conmigo\b/giu, to: "querés que nos veamos" },
	{ source: /(?:хочешь|есть желание).{0,20}(?:встретиться|увидеться)/iu,
	  spanish: /\bte apetece (?:que nos veamos|vernos)\b/giu, to: "tenés ganas de que nos veamos" },
	{ source: /^(?:ну[, ]+)?(?:ты )?(?:что делаешь|чем занимаешься)(?: сейчас)?[? ]*$/iu,
	  spanish: /\bqué estás haciendo\b/giu, to: "qué andás haciendo" },
	{ source: /(?:свободен|свободное время|ты свободен)/iu,
	  spanish: /\bte encuentras disponible\b/giu, to: "estás libre" },
	{ source: /(?<!\p{L})(?:мобильн(?:ый|ого|ому|ым|ом) телефон|мобильник|смартфон)(?!\p{L})/iu,
	  spanish: /\bteléfono móvil\b/giu, to: "celular" },
	{ source: /(?<!\p{L})компьютер(?:а|у|ом|е|ы|ов)?(?!\p{L})/iu,
	  spanish: /\bun ordenador\b(?=\s*(?:[.,;?!]|$))/giu, to: "una computadora" },
	{ source: /(?<!\p{L})компьютер(?:а|у|ом|е|ы|ов)?(?!\p{L})/iu,
	  spanish: /\bel ordenador\b(?=\s*(?:[.,;?!]|$))/giu, to: "la computadora" },
	{ source: /(?<!\p{L})компьютер(?:а|у|ом|е|ы|ов)?(?!\p{L})/iu,
	  spanish: /\bal ordenador\b(?=\s*(?:[.,;?!]|$))/giu, to: "a la computadora" },
	{ source: /(?<!\p{L})компьютер(?:а|у|ом|е|ы|ов)?(?!\p{L})/iu,
	  spanish: /\bdel ordenador\b(?=\s*(?:[.,;?!]|$))/giu, to: "de la computadora" },
	{ source: /(?<!\p{L})автобус(?:а|у|ом|е|ы|ов)?(?!\p{L})/iu,
	  spanish: /\bautobús\b/giu, to: "colectivo" },
	{ source: /(?:пошел|иди|пошли)\s+(?:к черту|к чертям|на хер|нахер|к черту)/iu,
	  spanish: /\bvete al carajo\b/giu, to: "andate al carajo" },
];

function preserveCase(match: string, replacement: string) {
	if (/^\p{Lu}/u.test(match)) return replacement.charAt(0).toUpperCase() + replacement.slice(1);
	return replacement;
}

// Used for one complete Apple result, and for a complete reconstructed message.
export function naturalizeSpanish(text: string, original: string): string {
	const source = normalized(original);
	if (!source || useFormalRegister(source, text)) return text;
	let output = text;
	for (const { source: trigger, spanish, to } of constructions) {
		if (!trigger.test(source)) continue;
		const next = adaptProse(output, plain => plain.replace(spanish, (match: string, ...args: unknown[]) => {
			const expanded = to.replace(/\$(\d+)/g, (_, n: string) => String(args[Number(n) - 1] ?? ""));
			return preserveCase(match, expanded);
		}));
		if (keepsSpanishMeaningMarkers(output, next)) output = next;
	}
	return output;
}

/** Split on actual sentence boundaries for outgoing messages. Never split a
 * URL, quoted phrase, code, decimal, or time; retain delimiters verbatim. */
export function chatChunks(text: string, outgoing: boolean): string[] {
	const delimiter = outgoing ? /[!?\n]+[ \t]*|\.(?=\s|$)[ \t]*/gu
		: /[,;!?\n]+[ \t]*|\.(?=\s|$)[ \t]*/gu;
	const ranges = Array.from(text.matchAll(protectedSpans), match =>
		[match.index!, match.index! + match[0].length] as const);
	const result: string[] = [];
	let start = 0;
	for (const match of text.matchAll(delimiter)) {
		const i = match.index!;
		if (ranges.some(([a, b]) => i >= a && i < b)) continue;
		result.push(text.slice(start, i), match[0]);
		start = i + match[0].length;
	}
	result.push(text.slice(start));
	return result;
}

/** Short incoming messages with one specific meaning confirmed by local
 * context. Context is never added to an Apple Translation request. */
export function contextualIncoming(line: string, history: readonly string[]): string | undefined {
	const talkingAboutTranslation = history.some(previous =>
		/\b(?:traductor|traducci[oó]n|traducir|traducís|traduce)\b|переводчик|перевод/iu.test(previous));
	if (line === "no suena natural") return "Звучит неестественно";
	if (talkingAboutTranslation && line === "no me va") return "Мне не заходит";
	if (talkingAboutTranslation && /^(?:no se ve natural|no parece natural)$/.test(line))
		return "Звучит неестественно";
	if (talkingAboutTranslation && /^(?:a ver yo|a ver a mi|deja que pruebe|voy a probar yo)$/.test(line))
		return "Дай я попробую";
	return undefined;
}
