import { inProse, intimateContext } from "./chat-language.ts";

function describeScent(words: string) {
	const parts = words.split(" y ");
	const names = parts.map(part => {
		if (/^(pija|chota|verga|poronga)$/.test(part)) return "членом";
		if (/^(huevos?|bolas)$/.test(part)) return "яйцами";
		if (part === "sudor") return "потом";
		return "";
	});
	return names.every(Boolean) ? names.join(" и ") : "";
}

// Templates require the entire clause. This keeps negatives, who is asking
// whom, and questions intact. The caller preserves punctuation and emoji.
export function incomingPhrase(line: string, history: readonly string[]): string | undefined {
	const intimate = intimateContext(history);
	if (line === "bb" && history.slice(0, 2).some(s => /\b(?:condoms?|forro|preservativo|bareback|a pelo)\b|презерватив/iu.test(s)))
		return "BB — без презерватива";
	if (line === "bb" && /^(?:hola|holi|hey|buenas|hola lindo)[!. ]*$/i.test(history[0] ?? "")) return "Малыш";
	if (!intimate && /^(?:fuck you|fuck u)$/.test(line)) return "Пошёл ты (в интимном контексте — «трахнуть тебя»)";
	if (line === "hard" && intimate) return "Жёстко";
	if (line === "raw" && intimate) return "Без презерватива";
	if (line === "bulto" && intimate) return "Выпуклость в паху";
	if (/^(?:soy|yo soy|yo) mas (?:pas|pass|pasivo|btm|bottom)$/.test(line)) return "Я скорее пассив";
	if (/^(?:soy|yo soy|yo) mas (?:act|activo|top)$/.test(line)) return "Я скорее актив";
	if (/^(?:soy|yo) pass$/.test(line)) return "Я пассив";
	if (/^(?:ese|tu|el|ese lindo) bulto (?:huele|tiene olor) (?:bien|rico)$/.test(line))
		return "У тебя там приятно пахнет?";
	if (/^(?:que (?:lindo|rico|buen) bulto|me gusta tu bulto)$/.test(line)) return "Мне нравится, как у тебя выпирает";
	if (/^(?:se (?:te )?(?:nota|marca|ve)) (?:el|tu) bulto$/.test(line)) return "У тебя выпирает в паху";

	const excitement = line.match(/^(no )?me (re )?(?:ceba|calienta|excita|prende)(?: (.+))?$/);
	if (excitement) {
		const [, negative, emphasis, subject] = excitement;
		const verb = negative ? "не заводит" : emphasis ? "очень заводит" : "заводит";
		if (!subject || subject === "eso") {
			if (line.includes("ceba") && !intimate) return "Мне это " + (negative ? "не " : emphasis ? "очень " : "") + "нравится";
			return "Меня это " + verb;
		}
		const [activity, scent] = subject.split(/ con (?:el )?olor a /);
		const position = activity!.match(/^(?:el |un )?(buen )?69$/);
		const smell = scent ? describeScent(scent) : "";
		if (position && (!scent || smell) && subject.split("olor a ").length <= 2) {
			return "Меня " + verb + " " + (position[1] ? "хорошая " : "") + "поза 69" +
				(smell ? ", когда пахнет " + smell : "");
		}
	}
	const oral = line.match(/^(te puedo|puedo|quiero|no quiero) (?:comer|chupar|mamar)(?:te)?( un (?:poquito|poco|toque|ratito))? (?:la|tu) (?:pija|chota|verga|poronga)( mientras te dedeo)?$/);
	if (oral) {
		const question = oral[1]!.includes("puedo");
		return (question ? "Можно" : oral[1] === "quiero" ? "Хочу" : "Не хочу") +
			(oral[2] ? " немного" : "") + " пососать у тебя" +
			(oral[3] ? ", пока я ласкаю тебя пальцами" : "") + (question ? "?" : "");
	}
	if (/^te dedeo$/.test(line)) return "Я ласкаю тебя пальцами";
	if (/^me dedeas$/.test(line)) return "Ты ласкаешь меня пальцами";
	if (/^(?:te puedo dedear|puedo dedearte)$/.test(line)) return "Можно поласкать тебя пальцами?";
	if (/^(?:me gusta|me encanta) (?:el )?olor a (?:pija|chota|verga) y (?:huevos?|bolas)$/.test(line))
		return "Мне нравится запах члена и яиц";

	const verb = line.replace(/^dont /, "don't ").match(/^(and |that i should |i wanna |i want to |i will |i'll |i can |can i |don't |do not )?(fuck(?:ing)?|breed(?:ing)?) (you|u|me)( (?:so |really )?hard)?$/);
	if (verb) {
		const [, prefix, action, person, hard] = verb;
		const me = person === "me";
		const breeding = action!.startsWith("breed");
		const neg = prefix === "don't " || prefix === "do not ";
		if (me && prefix && !neg && prefix !== "and ") return;
		if (neg && !me) return;
		const lead = neg ? "Не " : prefix === "and " ? "И " : prefix === "that i should " ? "Что мне стоит " :
			prefix === "can i " ? "Можно мне " : prefix === "i can " ? "Могу " :
			prefix === "i will " || prefix === "i'll " ? "Я " : prefix ? "Хочу " : "";
		const future = lead === "Я ";
		const base = breeding
			? (neg ? "кончай" : me ? "кончи" : future ? "кончу" : "кончить") + (me ? " в меня" : " в тебя")
			: (neg ? "трахай" : me ? "трахни" : future ? "трахну" : "трахнуть") + (me ? " меня" : " тебя");
		const answer = lead + (hard ? "жёстко " : "") + base;
		return answer[0]!.toUpperCase() + answer.slice(1) + (prefix === "can i " ? "?" : "");
	}
	return;
}

// For new sentence shapes, replace idioms with unambiguous source-language
// paraphrases and let Apple handle the surrounding grammar in one pass.
export function normalizeIncoming(text: string, english: boolean, intimate: boolean): string {
	return inProse(text, plain => {
		if (english) return plain
			.replace(/\bu\b/gi, "you").replace(/\bur\b/gi, "your")
			.replace(/\b(?:wanna)\b/gi, "want to").replace(/\bdont\b/gi, "don't")
			.replace(/\bbreeding (me|you)\b/gi, "ejaculating inside $1")
			.replace(/\bbreed (me|you)\b/gi, "ejaculate inside $1");
		const explicit = intimate || /\b(?:pija|chota|verga|poronga|culo|69|sexo|oral|dedeo)\b/i.test(plain);
		return plain
			.replace(/\bme re ceba\b(?!\s+(?:el |un )?mate\b)/gi, explicit ? "me excita mucho" : "me gusta mucho")
			.replace(/\bme ceba\b(?!\s+(?:el |un )?mate\b)/gi, explicit ? "me excita" : "me gusta")
			.replace(/\bme (?:comas|chupes|mames) (?:la|mi) (?:pija|chota|verga|poronga)\b/gi, "me hagas sexo oral")
			.replace(/\bte (?:coma|chupe|mame) (?:la|tu) (?:pija|chota|verga|poronga)\b/gi, "te haga sexo oral")
			.replace(/\bte dedeo\b/gi, "te acaricio íntimamente con los dedos")
			.replace(/\bme dede[aá]s\b/gi, "me acaricias íntimamente con los dedos")
			.replace(/\b(?:comer|mamar|chupar)(te)?( un (?:poquito|poco|toque))? (?:la|tu) (?:pija|chota|verga|poronga)\b/gi,
				(_, pronoun: string, amount: string) => "hacer" + (pronoun ?? "") + " sexo oral" + (amount ? " un poco" : ""))
			.replace(/\b(?:pija|chota|verga|poronga) y (?:huevos?|bolas)\b/gi, "pene y testículos")
			.replace(/\b(?:la|tu|mi) (?:pija|chota|verga|poronga)\b/gi, s => s.split(" ")[0]!.toLowerCase() === "la" ? "el pene" : s.split(" ")[0] + " pene")
			.replace(/\b(?:ese|tu|el) bulto\b/gi, s => explicit && !/\b(?:equipaje|maleta|paquete|viaje|caja)\b/i.test(plain) ? "el bulto en tu entrepierna" : s);
	});
}
