// Synthetic fixtures. "Apple" strings are representative test inputs;
// these are not measurements of Apple's live translation quality.
export const adaptationCases: readonly (readonly [string, string, string])[] = [
	["Давай проверим как работает мой переводчик, буду писать ерунду", "Vamos a comprobar cómo funciona mi traductor, escribiré tonterías.", "A ver qué tal anda mi traductor, voy a escribir pavadas."],
	["Давай посмотрим как работает приложение", "Vamos a ver cómo funciona la aplicación.", "A ver qué tal anda la aplicación."],
	["Я буду писать херню", "Escribiré tonterías.", "Voy a escribir boludeces."],
	["Я напишу ерунду", "Voy a escribir tonterías.", "Voy a escribir pavadas."],
	["Теперь нет проблем писать по-русски", "Bueno, ahora no hay problemas para escribir en ruso.", "Bueno, ahora puedo escribir en ruso sin drama."],
	["Сейчас писать на русском не проблема", "Ahora no hay problema para escribir en ruso.", "Ahora puedo escribir en ruso sin drama."],
	["Нам придётся это улучшить", "Bueno, entonces tendremos que mejorarlo.", "Bueno, entonces vamos a tener que mejorarlo."],
	["Тогда придётся улучшить", "Bueno, entonces tendremos que mejorarlo.", "Bueno, entonces habrá que mejorarlo."],
	["Я дам знать", "Te avisaré.", "Te voy a avisar."],
	["Как только смогу, напишу", "En cuanto pueda, te escribiré.", "Apenas pueda, te escribiré."],
	["Как только приеду, скажу", "En cuanto llegue, te diré.", "Apenas llegue, te diré."],
	["Я сейчас занят", "Estoy ocupado en este momento.", "Estoy ocupado ahora."],
	["Не переживай", "No te preocupes.", "No te hagas drama."],
	["Без проблем", "No hay ningún problema.", "No hay ningún drama."],
	["Без проблем", "No hay problema.", "No hay drama."],
	["Без проблем", "Podemos hacerlo sin problemas.", "Podemos hacerlo sin drama."],
	["Хочешь встретиться завтра?", "¿Quieres reunirte conmigo mañana?", "¿Querés que nos veamos mañana?"],
	["Хочешь встретиться?", "¿Te apetece vernos?", "¿Tenés ganas de que nos veamos?"],
	["Что делаешь?", "¿Qué estás haciendo?", "¿Qué andás haciendo?"],
	["Ты свободен сейчас?", "¿Te encuentras disponible ahora?", "¿Estás libre ahora?"],
	["У меня мобильный телефон", "Tengo un teléfono móvil.", "Tengo un celular."],
	["У меня компьютер", "Tengo un ordenador.", "Tengo una computadora."],
	["Сажусь на автобус", "Subo al autobús.", "Subo al colectivo."],
	["Иди к черту!", "¡Vete al carajo!", "¡Andate al carajo!"],
	["Можешь мне написать?", "¿Tú puedes escribirme?", "¿Vos podés escribirme?"],
	["Вы можете мне помочь?", "¿Usted puede ayudarme?", "¿Usted puede ayudarme?"],
	["Ты выходишь сегодня?", "¿Vos sales hoy?", "¿Vos salís hoy?"],
	["Что ты пьёшь?", "¿Qué tomas?", "¿Qué tomás?"],
	["Ты смотришь?", "¿Tú miras?", "¿Vos mirás?"],
	["Я купил минеральные соли", "Compré sales minerales.", "Compré sales minerales."],
	["Образцы дорогие", "Las muestras son caras.", "Las muestras son caras."],
	["Я буду писать текст", "Voy a escribir el texto.", "Voy a escribir el texto."],
	["Я буду писать текст", "Escribiré tonterías.", "Escribiré tonterías."],
	["Проверим, как работает система", "Vamos a comprobar cómo funciona el sistema.", "Vamos a comprobar cómo funciona el sistema."],
	["Как работает переводчик", 'Dijo "Tú quieres venir".', 'Dijo "Tú quieres venir".'],
	["Проверь, как работает переводчик", "https://example.org/quieres?q=1 @quieres", "https://example.org/quieres?q=1 @quieres"],
	["Хочешь прийти?", "¿Tú quieres venir? Tu nombre.", "¿Vos querés venir? Tu nombre."],
	["Я не хочу", "No quiero.", "No quiero."],
	["Не приезжай", "No vengas.", "No vengas."],
];

export const anchors = [
	"15:30", "12/08", "5.5", "50 USD", "AB-123", "@usuario_15",
	"#Belgrano", "https://example.org/tomas?q=1", "person@example.org",
	"🙂", "🇦🇷", '"Tú quieres"',
] as const;

// 16 different linguistic constructions x 12 critical token patterns = 192
// preservation checks, in addition to the whole-phrase cases above.
export const anchorCases = adaptationCases.slice(0, 16).flatMap(([source, apple]) =>
	anchors.map(anchor => [source + " " + anchor, apple + " " + anchor, anchor] as const));
