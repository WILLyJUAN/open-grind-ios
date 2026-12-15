import z from "zod";
import type { GridProfile, RenderedGridProfile } from "#lib/grid/grid.ts";
import { sortNearby } from "#lib/grid/smart-nearby.ts";
import { knownDistance, type NearbyProfile } from "#lib/grid/nearby.ts";

const en = {
	estimate: "Average for nearby cards, actual distance hidden",
	grid: "Grid", swipes: "Swipes", settings: "Swipe settings", greeting: "Message on right swipe",
	hide: "Hide people I’ve chatted with", apply: "Apply", cancel: "Cancel", block: "Block", send: "Send",
	next: "Next photo", previous: "Previous photo", loading: "Loading profiles…", retry: "Try again",
	empty: "No more matching profiles nearby", refresh: "Refresh", unknown: "Distance hidden", profile: "Profile",
	failed: "Couldn’t load this profile.", skip: "Skip", blocked: "Blocked", sent: "Sent",
	blockError: "Block not confirmed.", sendError: "Send not confirmed. Check the chat before retrying.",
	storage: "Couldn’t save swipe history on this device.", covered: "Profile photos are hidden in settings.",
};
const ru: typeof en = {
	estimate: "Среднее по соседним анкетам, реальная дистанция скрыта",
	grid: "Сетка", swipes: "Свайпы", settings: "Настройки свайпов", greeting: "Сообщение при свайпе вправо",
	hide: "Скрывать тех, с кем уже есть чат", apply: "Применить", cancel: "Отмена", block: "Блок", send: "Отправить",
	next: "Следующее фото", previous: "Предыдущее фото", loading: "Загрузка анкет…", retry: "Повторить",
	empty: "Рядом больше нет подходящих анкет", refresh: "Обновить", unknown: "Расстояние скрыто", profile: "Профиль",
	failed: "Не удалось загрузить анкету.", skip: "Пропустить", blocked: "Заблокировано", sent: "Отправлено",
	blockError: "Блокировка не подтверждена.", sendError: "Отправка не подтверждена. Проверь чат перед повтором.",
	storage: "Не удалось сохранить историю свайпов на устройстве.", covered: "Фото профилей скрыты в настройках.",
};
const es: typeof en = {
	estimate: "Promedio de las tarjetas cercanas, distancia real oculta",
	grid: "Cuadrícula", swipes: "Tarjetas", settings: "Ajustes de tarjetas", greeting: "Mensaje al deslizar a la derecha",
	hide: "Ocultar a quienes ya tienen un chat conmigo", apply: "Aplicar", cancel: "Cancelar", block: "Bloquear", send: "Enviar",
	next: "Foto siguiente", previous: "Foto anterior", loading: "Cargando perfiles…", retry: "Reintentar",
	empty: "No hay más perfiles cercanos con estos filtros", refresh: "Actualizar", unknown: "Distancia oculta", profile: "Perfil",
	failed: "No se pudo cargar el perfil.", skip: "Omitir", blocked: "Bloqueado", sent: "Enviado",
	blockError: "Bloqueo sin confirmar.", sendError: "Envío sin confirmar. Revisa el chat antes de reintentar.",
	storage: "No se pudo guardar el historial en el dispositivo.", covered: "Las fotos están ocultas en los ajustes.",
};
export function swipeLabels(locale: string) {
	const lang = locale.toLowerCase();
	return lang.startsWith("ru") ? ru : lang.startsWith("es") ? es : en;
}

export type Choice = "block" | "send";

// Display-only. Use the same filtered Browse order for both views. Never feed
// an estimate into sorting, filters, another estimate or a profile record.
export function neighbourMeans(rows: readonly NearbyProfile[]) {
	const estimates = new Map<number, number>();
	let left: number | null = null;
	const between: number[] = [];
	for (const row of rows) {
		const distance = knownDistance(row);
		if (distance === null) {
			if (left !== null && row.type === "rendered") between.push(row.id);
			continue;
		}
		if (left !== null && between.length) {
			const metres = Math.round((left + distance) / 2);
			for (const id of between) estimates.set(id, metres);
			between.length = 0;
		}
		left = distance;
	}
	return estimates;
}
export const defaultGreeting = "Hola, ¿cómo estás?";
export function direction(dx: number, dy: number, width: number): Choice | null {
	if (width <= 0 || Math.abs(dx) < Math.max(72, Math.min(width * 0.28, 135)) ||
		Math.abs(dx) < Math.abs(dy) * 1.5) return null;
	return dx > 0 ? "send" : "block";
}

export function candidates(profiles: readonly GridProfile[], me: number, excluded: ReadonlySet<number>,
	chats: ReadonlySet<number> | null) {
	const ids = new Set<number>();
	// Match Browse before removing cards, so a swipe doesn't move hidden-distance slots.
	return sortNearby(profiles, "smart").filter((p): p is RenderedGridProfile => {
		if (p.type !== "rendered" || !Number.isSafeInteger(p.id) || p.id <= 0 || p.id === me ||
			excluded.has(p.id) || ids.has(p.id) || !p.profilePhotosHashes?.some(hash => hash.trim())) return false;
		if (chats && (p.hasChattedInLast24Hrs || chats.has(p.id))) return false;
		ids.add(p.id);
		return true;
	});
}

const savedSettings = z.object({
	greeting: z.string().trim().min(1).max(500).catch(defaultGreeting),
	hideChats: z.boolean().catch(false),
	seen: z.array(z.int().positive()).catch([]),
});

export function swipeHistory(me: number) {
	const key = "swipe-profiles:v1:" + me;
	const seen = new Set<number>();
	let greeting = defaultGreeting;
	let hideChats = false;
	let unavailable = false;
	try {
		const data = savedSettings.parse(JSON.parse(localStorage.getItem(key) ?? "{}"));
		greeting = data.greeting;
		hideChats = data.hideChats;
		for (const id of data.seen) seen.add(id);
	} catch { unavailable = true; }

	return {
		greeting, hideChats, seen, unavailable,
		save(text: string, hide: boolean, id?: number) {
			if (id !== undefined) seen.add(id);
			try {
				localStorage.setItem(key, JSON.stringify({ greeting: text, hideChats: hide, seen: [...seen] }));
				return true;
			} catch { return false; }
		},
	};
}
