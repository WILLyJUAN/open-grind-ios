import { draftPhrase, intimateContext, language, localizeNouns, normalizeRussian } from "./chat-language.ts";
import { incomingPhrase, normalizeIncoming } from "./chat-idioms.ts";
import { adaptProse, chatChunks, contextualIncoming, keepsSpanishMeaningMarkers, naturalizeSpanish, useFormalRegister } from "./rioplatense-v2.ts";

// Exact chat phrases only. Never substitute a role, a sexual preference or
// a question about hosting inside an unrelated sentence or a negation.
type Pairs = [string, string][];
const incoming: Pairs = [
	["si|sisi|sii|siii|sip|sep", "Да"],
	["no|nop|nope|noo|nel", "Нет"],
	["capaz|puede ser|por ahi|quizas", "Может быть"],
	["xq|pq|x que|por que", "Почему?"],
	["tmb|yo tmb|yo tambien|yo tb|yo tbn", "Я тоже"],
	["yo tampoco|yo tmp", "Я тоже нет"],
	["cuando|para cuando", "Когда?"],
	["a que hora|que hora|a q hora|tipo que hora", "Во сколько?"],
	["que haces esta noche|planes para esta noche", "Какие планы на вечер?"],
	["que haces hoy|planes para hoy|que planes hoy", "Какие планы на сегодня?"],
	["que onda hoy|hoy te pinta|te pinta hoy|te va hoy", "Как насчёт сегодня?"],
	["tenes ganas de vernos|estas para vernos", "Есть желание увидеться?"],
	["donde nos vemos|donde nos juntamos|donde hacemos", "Где встретимся?"],
	["donde seria|donde seria eso", "А где именно?"],
	["vivis solo", "Ты живёшь один?"],
	["vivo solo|vivo solo aca", "Я живу один"],
	["estas solo|estas solo en casa", "Ты один дома?"],
	["sin apuro|sin apuros|no hay apuro", "Без спешки"],
	["de paso|estoy de paso|solo de paso", "Я здесь проездом"],
	["de visita|estoy de visita", "Я здесь в гостях"],
	["sale birra|pinta una birra|tomamos una birra|sale birrita", "Может, выпьем пива?"],
	["unos mates|pintan unos mates|tomamos unos mates|sale mate", "Выпьем мате?"],
	["pasame dire|pasa dire|pasame la dire|pasame la direccion", "Пришли адрес"],
	["estoy en el bondi|en el bondi", "Еду в автобусе"],
	["en el subte|estoy en el subte", "Я в метро"],
	["no doy mas|estoy hecho bolsa|estoy muerto", "Я вымотался"],
	["buen dia|buenos dias", "Доброе утро"],
	["buenas noches|buenas nochess", "Доброй ночи"],
	["hola todo bien|hola como andas|hola como va|holi como va|buenas como va|hola que tal|hola que onda", "Привет, как дела?"],
	["hola|holi|holis|holu|holus|ola|wenas|buenas|holaa|buenass|hla", "Привет"],
	["hola bb|holi bb|hola bebe|hola lindo|hola hermoso|hola guapo|hola rey|buenas lindo", "Привет, красавчик"],
	["que onda|q onda|q ondaa|que onda vos|que onda che|que ondaa|qonda|konda|que tal|como andas|como va|como va eso|como andamos", "Как дела?"],
	["que onda bb|que onda lindo|como andas lindo|como va lindo|todo bien bb", "Как дела, красавчик?"],
	["que haces|que haces ahora|que andas haciendo|en que andas|que andas haciendo ahora|que andas|que contas|qh", "Чем занимаешься?"],
	["que buscas bb|que buscas lindo|que buscas rey", "Что ищешь, красавчик?"],
	["que haces bb|que haces lindo", "Чем занимаешься, красавчик?"],
	["que buscas|que andas buscando|que te va|que te gusta|que onda buscas|que estas buscando|que pinta|en que plan|plan|buscas", "Что тебя интересует?"],
	["que sale|sale algo|pinta algo|sale|pinta|sale hoy|pinta hoy|te pinta algo", "Может, встретимся?"],
	["te copa|te va|te pinta|te cabe|te prendes|te sumas|te copas|te sirve|te interesa|te animas", "Ты за?"],
	["me copa|me pinta|me cabe|me va|me re va|me re copa|me prendo|re va|me sirve", "Я за"],
	["no me va|no me cabe|no me pinta|no me copa|paso|no da", "Мне это не подходит"],
	["te pinta vernos|nos vemos|nos juntamos|nos conocemos|te pinta juntarnos|queres que nos veamos|sale juntada", "Хочешь встретиться?"],
	["nos vemos hoy|nos juntamos hoy|te pinta vernos hoy|pinta vernos hoy|sale algo hoy", "Встретимся сегодня?"],
	["cuando podes|cuando estas libre|cuando te queda bien", "Когда тебе удобно?"],
	["tenes ganas|con ganas|andas con ganas", "Есть желание?"],
	["ahora podes|podes ahora|estas para ahora|para ahora|sale ahora|ahora te va", "Можешь сейчас?"],
	["al toque", "Сразу"],
	["en un toque|en un rato|en un ratito|en un toke|en un tok", "Через минутку"],
	["bancame|banca|aguanta|bancame un toque|banca un toque|dame un toque", "Подожди немного"],
	["ya fue|fue|dejalo", "Ладно, проехали"],
	["dale|dale dale|de una|deuna|d1|va de una|obvio|obvio que si|sabelo|re si|dale de una|joya|va|listo", "Договорились"],
	["todo bien y vos|bien y vos|todo joya y vos|bien vos|bien y tu", "Хорошо, а ты?"],
	["bien|todo bien|todo ok|todo tranqui|todo piola|todo joya|todo piola aca|todo de diez|de diez|de 10|todo tranqui por aca", "Всё хорошо"],
	["y vos|vos|y tu", "А ты?"],
	["posta|posta posta|la posta|en serio|de verdad", "Серьёзно?"],
	["ahre|ah re|ahree|ahre no|ndeah|na mentira|es joda|era joda|joda", "Шучу"],
	["tal cual|literal|lit", "Именно"],
	["ni ahi|ni en pedo|ni loco|ni a palos|olvidate de eso", "Ни за что"],
	["no pasa nada|no hay drama|sin drama|no hay problema|cero drama|tranqui|tranqui todo bien|ntp", "Без проблем"],
	["que se yo|qsy|qcy|yqs|ni idea|no se|ns", "Понятия не имею"],
	["nada|aca nada", "Ничего особенного"],
	["al pedo|estoy al pedo|aca al pedo|re al pedo|estoy re al pedo|aca aburrido", "Скучаю, делать нечего"],
	["tengo fiaca|que fiaca|me da paja|que paja|alta paja", "Как же лень"],
	["estoy laburando|aca laburando|laburando|en el laburo", "Я на работе"],
	["recien salgo del laburo|sali del laburo", "Только что вышел с работы"],
	["estoy en casa|aca en casa|en casa", "Я дома"],
	["estoy solo|solo en casa|estoy solo en casa", "Я один"],
	["no estoy solo|no estoy solo en casa", "Я не один"],
	["che|che boludo|che bolu", "Слушай"],
	["un bajon|que bajon|alto bajon|un garron|que garron", "Вот облом"],
	["que quilombo|alto quilombo|un quilombo", "Ну и бардак"],
	["lpm|lrpm|lptm|la puta madre", "Блин!"],
	["perdon colgue|colgue|me colgue|disculpa colgue", "Извини, отвлёкся"],
	["no cuelgues|no me cuelgues", "Не пропадай"],
	["te aviso|te chiflo|te pego un grito", "Я дам знать"],
	["avisa|avisame|chiflame|pega el grito", "Дай знать"],
	["te escribo despues|despues te hablo|despues hablamos|hablamos despues", "Спишемся позже"],
	["de donde sos|de donde|de que zona sos|por donde vivis|donde vivis|zona|que zona|de que barrio sos", "Ты откуда, из какого района?"],
	["donde andas|donde estas|por donde estas|por donde andas|donde|por donde", "Ты сейчас где?"],
	["estas cerca|andas cerca|cerca", "Ты рядом?"],
	["aca cerca|estoy cerca|ando cerca|estoy a unas cuadras", "Я неподалёку"],
	["estoy llegando|ya llego|ya casi estoy", "Я уже подхожу"],
	["estoy abajo|aca abajo", "Я внизу"],
	["voy|ahi voy|ya voy|estoy yendo|voy para alla|voy para ahi|estoy en camino", "Я уже в пути"],
	["venis|te venis|podes venir|te acercas|te moves|te podes mover|te llegas", "Сможешь подъехать?"],
	["voy yo|me acerco|puedo ir|me puedo mover|me muevo", "Я могу подъехать"],
	["veni|venite|pasate|caete|veni a casa|venite a casa", "Заезжай ко мне"],
	["pasame ubi|pasa ubi|manda ubi|mandame ubi|pasame tu ubi|manda ubicacion|pasame ubicacion|me pasas ubi|ubi|ubica", "Пришли геолокацию"],
	["tenes lugar hoy|hoy tenes lugar|recibis hoy", "Можешь сегодня принять у себя?"],
	["tenes lugar|tenes donde|tenes dpto|tenes departamento|hay lugar|con lugar vos|lugar|lugar vos|recibis|podes recibir|host", "Можешь принять у себя?"],
	["tenes lugar ahora|recibis ahora", "Можешь принять у себя сейчас?"],
	["tengo lugar|con lugar|c/lugar|c/lug|c/lgr|clugar|yo tengo lugar|tengo donde|recibo|puedo recibir|en casa puedo|can host", "Могу принять у себя"],
	["sin lugar|s/lugar|s/lug|s/lgr|no tengo lugar|no tengo donde|no recibo|hoy no tengo lugar|no puedo recibir|cant host|can't host", "Не могу принять у себя"],
	["en tu casa|en la tuya|en lo de vos|en tu depto", "У тебя?"],
	["en mi casa|en la mia|en lo de casa|en mi depto", "У меня"],
	["telo|al telo|vamos a un telo|sale telo|pinta telo", "В отель на пару часов?"],
	["capital|capital federal|caba", "Буэнос-Айрес, город"],
	["gba|gran buenos aires|conurbano", "Пригороды Буэнос-Айреса"],
	["bs as|bsas|baires|buenos aires", "Буэнос-Айрес"],
	["zona norte|zn", "Северные пригороды"],
	["zona sur|zs", "Южные пригороды"],
	["zona oeste|zo", "Западные пригороды"],
	["foto|fotito|fotos|pasa foto|manda foto|tenes foto|tenes fotos|pasas foto|me pasas foto|mandas foto|pic|pics", "Пришлёшь фото?"],
	["cara|carita|rostro|face|facepic|face pic|foto cara|foto de cara|foto de rostro|tenes de cara|mostras cara|manda cara|pasa cara", "Можно фото лица?"],
	["cuerpo|de cuerpo|foto cuerpo|foto de cuerpo|body pic", "Можно фото в полный рост?"],
	["mas fotos|mas pics|more pics|mas fotitos", "Есть ещё фото?"],
	["album|abris album|pasa album|me abris el album|compartis album", "Покажешь альбом?"],
	["intercambiamos|intercambio|cambiamos fotos|intercambiamos fotos|swap|trade", "Обменяемся фото?"],
	["no mando cara|sin cara|no paso cara|no muestro cara", "Лицо не показываю"],
	["npnc|sin foto no chat|sin foto no respondo|sin foto no contesto|no pic no chat", "Без фото не общаюсь"],
	["sin foto de cara no respondo|sin cara no chat|no face no chat|nfnc", "Без фото лица не общаюсь"],
	["no taps|sin taps", "Без тапов"],
	["pasame tu ig|tenes ig|ig|insta|pasas ig", "Дашь свой Instagram?"],
	["tenes wpp|tenes wsp|pasame tu wpp|wpp|wsp|vamos a whatsapp", "Перейдём в WhatsApp?"],
	["act con lugar|activo con lugar|soy activo con lugar|activo c/lugar", "Актив, могу принять у себя"],
	["pas con lugar|pasivo con lugar|soy pasivo con lugar|pasivo c/lugar", "Пассив, могу принять у себя"],
	["vers con lugar|versatil con lugar|soy versatil con lugar", "Универсал, могу принять у себя"],
	["rol|que rol|que rol sos|sos que|que sos|que onda tu rol|como sos de rol|de que jugas", "Какая у тебя роль?"],
	["act o pas|activo o pasivo|a o p|act pas|a p|a/p|act/pas|top or bottom", "Актив или пассив?"],
	["sos activo|sos act|sos top", "Ты актив?"],
	["sos pasivo|sos pas|sos bottom", "Ты пассив?"],
	["sos versatil|sos vers|sos inter", "Ты универсал?"],
	["no soy activo|no soy act|no soy top", "Я не актив"],
	["no soy pasivo|no soy pas|no soy btm", "Я не пассив"],
	["no soy versatil|no soy vers", "Я не универсал"],
	["soy activo|soy act|soy top|yo activo|yo act", "Я актив"],
	["soy pasivo|soy pas|soy btm|yo pasivo|yo pas", "Я пассив"],
	["soy versatil|soy vers|soy inter|yo vers|soy ambos", "Я универсал"],
	["activo|act|activ|ac|top", "Актив"],
	["pasivo|pas|pasiv|bottom|btm|bttm", "Пассив"],
	["versatil|vers|inter|versat|versatile", "Универсал"],
	["vers act|vers activo|versatil activo|mas act|mas activo|inter act|vers top|versact", "Универсал, чаще актив"],
	["vers pas|vers pasivo|versatil pasivo|mas pas|mas pasivo|inter pas|vers btm|verspas", "Универсал, чаще пассив"],
	["activo solo|solo activo|solo act|activo 100|100 activo|top only", "Только актив"],
	["pasivo solo|solo pasivo|solo pas|pasivo 100|100 pasivo|bottom only", "Только пассив"],
	["side|sin penetracion|solo sin penetracion", "Без проникновения"],
	["busco activo|busco act|busco top", "Ищу актива"],
	["busco pasivo|busco pas|busco btm", "Ищу пассива"],
	["busco versatil|busco vers|busco inter", "Ищу универсала"],
	["discreto|discre|disc|discr|perfil bajo|soy discreto|reservado|dl|down low|tapado", "Не афиширую"],
	["discrecion|discrecion total|cero exposicion|con discrecion", "Всё конфиденциально"],
	["sos discreto|sos discre|sos disc", "Это останется между нами?"],
	["fuera del closet|fuera del armario|asumido", "Открыто говорю о своей ориентации"],
	["sin pluma|cero pluma", "Без манерности"],
	["con pluma|plumoso|fem|afeminado", "Женственный"],
	["masc|masculino|varonil", "Мужественный"],
	["masc4masc|masc x masc|masc por masc", "Мужественный ищет мужественного"],
	["oso|bear", "Медведь"],
	["osito|cachorro|cub", "Медвежонок"],
	["otter|nutria", "Стройный волосатый парень"],
	["twink|twinkie", "Твинк"],
	["daddy|papi maduro", "Дэдди"],
	["maduro|maduros", "Зрелый мужчина"],
	["chongo|chonguito|garche fijo", "Парень для встреч без обязательств"],
	["busco chongo|busco garche fijo", "Ищу постоянного партнёра без обязательств"],
	["hetero curioso|heterocurioso|hetero curio|curioso|bicurious", "Интересно попробовать с парнем"],
	["bi|bisex|bisexual", "Бисексуал"],
	["en pareja|estoy en pareja|tengo novio", "Я в отношениях"],
	["pareja abierta|relacion abierta|en pareja abierta", "Открытые отношения"],
	["somos dos|somos pareja|somos 2", "Нас двое"],
	["trio|sale trio|para trio|de a tres", "Втроём?"],
	["hmu|hablame|escribime|manda msj|mandame msj", "Напиши мне"],
	["mandas primero|vos primero|primero vos", "Сначала ты"],
	["sin foto no|no pic no reply|npnr", "Без фото не отвечаю"],
	["foto de ahora|foto actual|foto de hoy", "Есть свежее фото?"],
	["touch and go|toco y me voy|un toque y me voy", "Разовая встреча"],
	["busco algo tranqui|algo tranqui", "Хочется чего-то спокойного"],
	["sin compromiso|nsa|sin ataduras|algo casual|casual", "Без обязательств"],
	["fwb|amigos con derechos|amigovios|amigos con beneficios|amigarches", "Дружба с сексом"],
	["ltr|algo serio|relacion seria|busco algo serio", "Серьёзные отношения"],
	["solo amigos|solo amistad|amistad", "Только дружба"],
	["solo charla|solo charlar|solo chat|charlar", "Просто пообщаться"],
	["lo que pinte|lo que se de|lo que surja|viendo que onda|viendo que pinta|fluir|lo que salga", "Как пойдёт"],
	["sin vueltas|sin vueltas ni histeriqueos|sin histeriqueos|sin vuelteras|sin vueltas por favor", "Давай без игр"],
	["morbo|morbitos|que morbo|que morbos tenes|que te da morbo|que te calienta", "Что тебя заводит?"],
	["morboso|morbo total|morbo mal", "Люблю пошлости"],
	["caliente|re caliente|estoy caliente|estoy re caliente|ando caliente|al palo|estoy al palo|estoy re al palo|ando al palo|estoy duro", "Я возбуждён"],
	["me calentas|me re calentas|me pones al palo|me pones caliente", "Ты меня заводишь"],
	["me gustas|me re gustas|me encantas", "Ты мне очень нравишься"],
	["que lindo|que lindo sos|que hermoso|sos hermoso|sos re lindo|lindo|hermoso|bombon|que bombon|fachero|que facha", "Красавчик"],
	["que bueno estas|estas re bueno|estas bueno|que rico|que rico estas|estas fuerte|estas re fuerte|que fuerte estas|sos un fuego", "Ты очень сексуальный"],
	["garche|garchar|coger|polvo|un polvo|sexo|solo sexo|solo garche", "Секс"],
	["pinta garche|sale garche|sale polvo|queres coger|cogemos|garchamos|pinta coger", "Хочешь секса?"],
	["rapidito|un rapido|un rapidito|express|quickie", "Секс по-быстрому"],
	["previa|buena previa|juego previo", "Прелюдия"],
	["besos|chapar|chape|transar|franeleo", "Поцелуи и ласки"],
	["solo besos|solo chape", "Только поцелуи"],
	["paja|pajita|pajas|bator", "Мастурбация"],
	["paja mutua|pajas mutuas", "Взаимная мастурбация"],
	["oral|pete|pt|mamada|chupada|chupar", "Оральный секс"],
	["solo oral|solo pete|solo pt", "Только оральный секс"],
	["dar oral|hago oral|hago pete|te la chupo", "Делаю минет"],
	["recibir oral|busco oral|que me la chupen", "Хочу, чтобы мне сделали минет"],
	["beso negro|rimming", "Римминг"],
	["pija|poronga|verga|chota|garcha|japi|pito", "Член"],
	["cola|culo|orto|colita|toto", "Задница"],
	["dotado|bien dotado|vergudo|pijudo|hung", "С большим членом"],
	["cuanto te mide|cuanto medis de pija|cuantos cm|medida", "Какой размер?"],
	["preservativo|condon", "Презерватив"],
	["forro", "Презерватив или ругательство, зависит от контекста"],
	["sos un forro|que forro|alto forro", "Ну ты и козёл"],
	["c/forro|c/preservativo|con forro|con preservativo|con condon|con proteccion|con goma", "С презервативом"],
	["siempre con forro|solo con forro|si o si con forro|solo con preservativo|siempre con preservativo|con forro siempre", "Только с презервативом"],
	["s/forro|s/preservativo|sin forro|sin preservativo|sin condon|a pelo|bareback|raw|raw only|sin goma|sexo bb", "Без презерватива"],
	["sin forro no|sin preservativo no|no sin forro|no hago bareback|no bb|no a pelo", "Без презерватива не согласен"],
	["bb", "BB — «малыш» или «без презерватива», зависит от контекста"],
	["bb o con forro|con o sin forro|con o sin preservativo", "С презервативом или без?"],
	["prep", "PrEP (доконтактная профилактика ВИЧ)"],
	["en prep|estoy en prep|tomo prep", "Принимаю PrEP"],
	["indetectable|soy indetectable|undetectable", "Неопределяемая вирусная нагрузка"],
	["anon|anonimo|anonimos", "Анонимно"],
	["dom|dominante", "Доминант"],
	["sub|sumiso|sumi", "Сабмиссив"],
	["ahora|ya|rn|ahora mismo", "Сейчас"],
	["hoy no|hoy no puedo", "Сегодня не могу"],
	["ahora no|ahora no puedo", "Сейчас не могу"],
	["no quiero|no tengo ganas", "Не хочу"],
	["no me interesa", "Мне неинтересно"],
	["para por favor|basta|frena", "Остановись"],
	["tqm|tkm|te quiero mucho", "Очень тебя люблю"],
	["gracias|grx|grax|gracias che", "Спасибо"],
	["chau|chauu|nos vemos despues|nos vemos luego", "До встречи"],
];

const outgoing: Pairs = [
	["доброе утро|доброго утра", "Buen día"],
	["доброй ночи|спокойной ночи", "Buenas noches"],
	["привет|приветик|прив|здравствуй", "Hola"],
	["привет красавчик|привет красивый|привет милый|привет малыш", "Hola, lindo"],
	["красавчик|красивый|милый", "Lindo"],
	["как дела|как ты|как твои дела|как оно|как ты там", "¿Cómo andás?"],
	["что делаешь|чем занимаешься|чем занят|что ты делаешь|чем ты занимаешься", "¿Qué hacés?"],
	["привет как дела|привет как ты", "Hola, ¿cómo andás?"],
	["как дела красавчик|как ты красавчик", "¿Cómo andás, lindo?"],
	["нормально|все хорошо|хорошо|все отлично", "Todo bien"],
	["а ты|а у тебя|а ты как", "¿Y vos?"],
	["спасибо|благодарю", "Gracias"],
	["давай|ладно|договорились|ок|окей", "Dale"],
	["да|ага", "Sí"],
	["нет|неа", "No"],
	["без проблем|не переживай|все нормально", "Tranqui"],
	["серьезно|правда", "¿Posta?"],
	["я шучу|шучу", "Es joda"],
	["не знаю|хз", "No sé"],
	["я дома|дома", "Estoy en casa"],
	["я на работе", "Estoy en el trabajo"],
	["скучаю от безделья|мне скучно", "Estoy aburrido"],
	["нечего делать", "No tengo nada que hacer"],
	["что ищешь|что ты ищешь|кого ищешь|что тебя интересует", "¿Qué buscás?"],
	["как пойдет|как получится|по ситуации", "Lo que pinte"],
	["ищу отношения|ищу серьезные отношения", "Busco algo serio"],
	["просто пообщаться|просто поболтать", "Solo charlar"],
	["без обязательств", "Sin compromiso"],
	["хочешь встретиться|хочешь увидеться|встретимся|давай встретимся|увидимся|может встретимся", "¿Te pinta vernos?"],
	["хочешь встретиться сегодня|хочешь сегодня встретиться|встретимся сегодня|сегодня встретимся|увидимся сегодня|давай встретимся сегодня|давай сегодня встретимся", "¿Te pinta vernos hoy?"],
	["свободен|ты свободен", "¿Estás libre?"],
	["ты сейчас свободен|сейчас свободен", "¿Estás libre ahora?"],
	["можешь сейчас|сейчас можешь|ты можешь сейчас", "¿Podés ahora?"],
	["когда можешь|когда ты можешь|когда тебе удобно", "¿Cuándo podés?"],
	["во сколько|в какое время", "¿A qué hora?"],
	["откуда ты|ты откуда|откуда|где ты живешь|где живешь|какой район", "¿De qué zona sos?"],
	["ты где|где ты|ты сейчас где|где ты сейчас", "¿Por dónde andás?"],
	["ты рядом|ты близко", "¿Estás cerca?"],
	["я рядом|я недалеко", "Estoy cerca"],
	["можешь сегодня принять|можешь принять сегодня|у тебя сегодня можно|сегодня есть место", "¿Tenés lugar hoy?"],
	["можешь принять|можешь принять у себя|у тебя есть место|у тебя можно|есть место|можно к тебе|ты принимаешь", "¿Tenés lugar?"],
	["у меня есть место|могу принять|могу принять у себя|у меня можно", "Tengo lugar"],
	["у меня нельзя|нет места|не могу принять|у меня нет места|не могу принять у себя", "No tengo lugar"],
	["сможешь приехать|можешь приехать|ты приедешь|можешь подъехать|приедешь", "¿Podés venir?"],
	["приезжай|приезжай ко мне|заезжай", "Venite"],
	["приедешь сегодня|сможешь приехать сегодня|можешь сегодня приехать", "¿Podés venir hoy?"],
	["могу приехать|я могу приехать|могу подъехать", "Me puedo acercar"],
	["уже еду|я уже еду|уже иду", "Ya estoy yendo"],
	["подожди минутку|подожди немного", "Bancame un toque"],
	["скинь геолокацию|пришли геолокацию|скинь локацию", "Pasame tu ubicación"],
	["дай знать", "Avisame"],
	["напиши мне", "Escribime"],
	["пришлешь фото|скинешь фото|есть фото|можно фото|покажешь фото", "¿Me pasás una foto?"],
	["пришли фото|скинь фото|отправь фото", "Mandame una foto"],
	["можно фото лица|покажешь лицо|есть фото лица", "¿Tenés foto de cara?"],
	["обменяемся фото|поменяемся фото", "¿Intercambiamos fotos?"],
	["ты мне нравишься", "Me gustás"],
	["ты мне очень нравишься", "Me gustás mucho"],
	["ты красавчик|ты очень красивый|ты красивый|какой ты красивый", "Sos re lindo"],
	["ты меня заводишь|ты меня возбуждаешь", "Me calentás"],
	["какая у тебя роль|какая роль|ты кто по роли|роль", "¿Qué rol sos?"],
	["я актив|актив", "Soy activo"],
	["я больше пассив|я скорее пассив|я чаще пассив|больше пассив", "Soy más pasivo"],
	["я больше актив|я скорее актив|я чаще актив|больше актив", "Soy más activo"],
	["как тебе|ну как тебе|тебе нравится", "¿Te gusta?"],
	["как тебе идея|как тебе такой план", "¿Qué te parece el plan?"],
	["письмо", "carta"],
	["член клуба", "miembro del club"],
	["хуй знает", "Ni puta idea"],
	["хз вообще|я хз", "Ni idea"],
	["без резинки не хочу|только в резинке", "Solo con preservativo"],
	["покажи фото|покажи фотку", "Mostrame una foto"],
	["скинь фотку", "Mandame una foto"],
	["давай увидимся завтра|хочешь встретиться завтра|может завтра встретимся", "¿Te pinta vernos mañana?"],
	["ты где сейчас|где сейчас", "¿Por dónde andás ahora?"],
	["как насчет завтра|давай завтра|может завтра", "¿Te pinta mañana?"],
	["покажи мне|покажи", "Mostrame"],
	["покажешь", "¿Me mostrás?"],
	["хочу увидеть тебя|хочу тебя увидеть|я хочу тебя увидеть", "Tengo ganas de verte"],
	["хочешь приехать ко мне|хочешь ко мне", "¿Te pinta venir a casa?"],
	["давай выпьем пива|выпьем пива", "¿Te pinta tomar una birra?"],
	["поехали ко мне|пойдем ко мне", "¿Vamos a casa?"],
	["ты мне нравишься очень|ты мне реально нравишься", "Me re gustás"],
	["я пассив|пассив", "Soy pasivo"],
	["я универсал|универсал", "Soy versátil"],
	["ты актив", "¿Sos activo?"],
	["ты пассив", "¿Sos pasivo?"],
	["только с презервативом", "Solo con preservativo"],
	["всегда с презервативом", "Siempre con preservativo"],
	["без презерватива нет|без презерватива не согласен", "Sin preservativo no"],
	["не хочу|я не хочу", "No quiero"],
	["не могу сейчас|сейчас не могу", "Ahora no puedo"],
	["сегодня не могу|не могу сегодня", "Hoy no puedo"],
	["остановись|хватит|стоп", "Pará"],
];

function key(text: string) {
	return text.toLowerCase().replace(/’/g, "\u0027").replace(/ё/g, "е").replace(/[áéíóúü]/g,
		(c) => "aeiouu"["áéíóúü".indexOf(c)]!).replace(/\s+/g, " ").trim();
}

function index(entries: Pairs) {
	const map = new Map<string, string>();
	for (const [aliases, value] of entries)
		for (const alias of aliases.split("|")) map.set(key(alias), value);
	return map;
}

const es = index(incoming);
const ru = index(outgoing);
const abbreviations = index([
	["q|k|ke|qe", "que"], ["xq|xk|pq|porq|xque", "porque"],
	["tns|tnes|tens", "tenés"], ["tng|tngo", "tengo"], ["stoy|toy|stoi", "estoy"],
	["stas|tas", "estás"], ["dnd|dnde", "dónde"], ["d", "de"],
	["hcs|hces|aces", "hacés"], ["qhs|qhcs", "qué hacés"], ["cmo", "cómo"],
	["tmb|tb|tbn|tamb", "también"], ["tmp|tamp", "tampoco"], ["bn", "bien"],
	["td|tdo", "todo"], ["nd|nda", "nada"], ["qn", "quién"], ["dps|dsps|dsp", "después"],
	["x", "por"], ["xfa|xfi|porfa|porfis", "por favor"], ["msj|msje", "mensaje"],
	["mñn|mñna", "mañana"], ["finde", "fin de semana"], ["vdd", "verdad"],
	["t", "te"], ["m", "me"], ["act", "activo"], ["pas", "pasivo"], ["vers", "versátil"], ["pds", "podés"], ["qres|kres|qrs", "querés"],
	["busks|bscs", "buscás"], ["lgr|lgar|lug", "lugar"], ["depto|dpto", "departamento"],
	["laburo", "trabajo"], ["laburar", "trabajar"], ["laburando", "trabajando"],
	["laburas", "trabajas"], ["bondi", "autobús"], ["subte", "metro"],
	["birra|birrita", "cerveza"], ["birras", "cervezas"], ["morfar", "comer"],
	["guita", "dinero"], ["pibe", "chico"], ["pibes", "chicos"],
	["telo", "hotel por horas"], ["garchar", "tener sexo"], ["garche", "sexo casual"],
	["chongo", "amante"], ["chamuyar", "coquetear"], ["chapar", "besarse"],
	["fiaca", "pereza"], ["quilombo", "lío"], ["copado", "genial"], ["piola", "genial"],
	["tranqui", "tranquilo"], ["bld|bldo|bolu", "boludo"], ["wpp|wsp", "WhatsApp"],
	["ig", "Instagram"], ["ubi", "ubicación"],
]);

// Keep URLs, handles, email addresses and alphanumeric codes intact.
const tokens = /(?:https?:\/\/|www\.)\S+|[\w.+-]+@[\w.-]+|[@#][\p{L}\d_.]+|[\p{L}\p{M}\d_]+/giu;
function substitute(text: string, table: Map<string, string>, accentSensitive = false) {
	return text.replace(tokens, word => {
		const replacement = table.get(accentSensitive ? word.toLowerCase() : key(word));
		if (!replacement) return word;
		return accentSensitive && /^\p{Lu}/u.test(word)
			? replacement[0]!.toUpperCase() + replacement.slice(1) : replacement;
	});
}

const voseo = new Map(Object.entries({
	tú: "vos", contigo: "con vos", eres: "sos", tienes: "tenés", quieres: "querés",
	puedes: "podés", haces: "hacés", dices: "decís", sabes: "sabés", vienes: "venís",
	vives: "vivís", buscas: "buscás", prefieres: "preferís", entiendes: "entendés",
	andas: "andás", trabajas: "trabajás", necesitas: "necesitás",
	piensas: "pensás", llegas: "llegás", envías: "enviás",
	conoces: "conocés", gustas: "gustás",
	sientes: "sentís", duermes: "dormís",
	dime: "decime", cuéntame: "contame", escríbeme: "escribime",
	avísame: "avisame", pásame: "pasame", mándame: "mandame", envíame: "mandame",
	llámame: "llamame", muéstrame: "mostrame", espérame: "esperame",
	vente: "venite", apartamento: "departamento",
	traes: "traés", crees: "creés", vuelves: "volvés",
	llevas: "llevás", comentas: "comentás",
	recuerdas: "recordás", pareces: "parecés", eliges: "elegís",
	mándamelo: "mandámelo", enséñame: "mostrame",
	cuídate: "cuidate", quédate: "quedate", acércate: "acercate",
	vete: "andate", hazlo: "hacelo", hazme: "haceme",
	siéntate: "sentate", relájate: "relajate",
}));

export function argentine(text: string, original = "") {
	if (useFormalRegister(original, text)) return text;
	const ambiguous = new Map(Object.entries({
		sales: "salís", muestras: "mostrás", tomas: "tomás", pasas: "pasás", quedas: "quedás", miras: "mirás", hablas: "hablás",
	}));
	const local = adaptProse(text, plain => {
		const explicit = plain.replace(/\b(tú|vos)(\s+(?:no\s+)?)(sales|muestras|tomas|pasas|quedas|miras|hablas)\b/giu,
			(_, subject: string, gap: string, verb: string) =>
				subject + gap + ambiguous.get(verb.toLowerCase()));
		const interrogative = explicit.replace(/(¿(?:a qué hora|cuándo|qué|por dónde|dónde|cómo)\s+)(sales|tomas|pasas|quedas|miras|hablas)\b/giu,
			(_, prefix: string, verb: string) => prefix + ambiguous.get(verb.toLowerCase()));
		// For bare ven/mira, only an affirmative imperative at the start is
		// unambiguous. Other words might be nouns or third-person verbs.
		return substitute(localizeNouns(interrogative, original), voseo, true)
			.replace(/^(¿?)(ven|mira)(?=\s+(?:aquí|acá|a casa|conmigo|esto|eso)\b|[.!]|$)/iu,
				(_, sign: string, verb: string) => sign + (verb.toLowerCase() === "ven" ? "Vení" : "Mirá"))
			.replace(/\b([Pp]ara|[Aa]|[Dd]e|[Pp]or|[Ss]in) ti\b/g, "$1 vos")
			.replace(/\b([Qq]uerés) (?:quedar|reunirte conmigo)(?=[ ?!.]|$)/g, "$1 que nos veamos");
	});
	const safe = keepsSpanishMeaningMarkers(text, local) ? local : text;
	return naturalizeSpanish(safe, original);
}

export type Piece = { literal: string } | { apple: string };
export function plan(text: string, reverse: boolean, history: readonly string[] = []): Piece[] {
	const dictionary = reverse ? ru : es;
	const direct = (part: string): string | undefined => {
		const suffix = part.match(/(\s*\p{Extended_Pictographic}[\p{Extended_Pictographic}\p{Emoji_Modifier}\s\uFE0F\u200D]*)$/u);
		if (suffix && suffix.index) {
			const body = direct(part.slice(0, suffix.index));
			if (body) return body + suffix[0];
		}
		const cleaned = key(part.replace(/[¡!¿?.,;:\s…]+$/gu, "").replace(/^[¡¿\s]+/u, ""));
		const expanded = reverse || language(part, []) === "en" ? cleaned : key(substitute(cleaned, abbreviations));
		if (!reverse && !dictionary.has(expanded)) {
			// Greetings are often run together without any punctuation.
			const greeting = /^(que onda bb|que onda|hola bb|hola|che) (.+)$/.exec(expanded);
			if (greeting) {
				const second = es.get(greeting[2]!);
				const first = es.get(greeting[1]!);
				if (first && second) return first + (first.endsWith("?") ? " " : "! ") + second;
			}
		}
		if (!reverse && expanded.endsWith(" y vos")) {
			const first = es.get(expanded.slice(0, -6));
			if (first) return first + (first.endsWith("?") ? " А ты?" : ", а ты?");
		}
		const value = (reverse ? draftPhrase(cleaned) : contextualIncoming(expanded, history) ?? incomingPhrase(expanded, history))
			?? dictionary.get(cleaned) ?? dictionary.get(expanded);
		if (!value) return;
		if (/[?？]\s*$/u.test(part) && !value.endsWith("?")) return (reverse ? "¿" : "") + value + "?";
		return value;
	};
	const exact = direct(text);
	if (exact) return [{ literal: exact }];
	if (reverse) text = text.replace(/^привет,\s+(красавчик|милый|малыш|красивый)(?=[,!.?\s]|$)/iu, "привет $1");
	// Keep outgoing clauses joined across commas and semicolons. Known
	// standalone sentences still use the dictionary; unknown text stays intact.
	const chunks = chatChunks(text, reverse);
	const result: Piece[] = [];
	let unknown = "";
	let currentLanguage = "auto";
	function flush() {
		if (!unknown) return;
		const english = !reverse && language(unknown, history) === "en";
		const source = reverse ? normalizeRussian(unknown) :
			normalizeIncoming(english ? unknown : adaptProse(unknown, plain => substitute(plain, abbreviations)), english, intimateContext(history));
		if (/\p{L}/u.test(source)) {
			const tail = source.length - source.trimEnd().length;
			result.push({ apple: source.trimEnd() });
			if (tail) result.push({ literal: source.slice(-tail) });
		} else result.push({ literal: source });
		unknown = "";
		currentLanguage = "auto";
	}
	for (let i = 0; i < chunks.length; i += 2) {
		const part = chunks[i]!;
		const separator = chunks[i + 1] ?? "";
		const value = direct(part + separator.trim());
		if (!value) {
			if (!reverse && part.trim()) {
				const nextLanguage = language(part, []);
				if (nextLanguage !== "auto") {
					if (currentLanguage !== "auto" && nextLanguage !== currentLanguage) flush();
					currentLanguage = nextLanguage;
				}
			}
			unknown += part + separator;
			continue;
		}
		flush();
		result.push({ literal: value + (/[?!]$/.test(value) ? separator.replace(/^[?!,;.]+/, "") : separator) });
	}
	flush();
	return result;
}
