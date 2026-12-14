import z from "zod";
import { accountEpoch, isAccountEpochCurrent, registerAccountCache } from "#lib/api/account-caches.ts";
import { getBlockedUsers } from "#lib/api/browse/blocks.ts";
import { getHiddenUsers } from "#lib/api/browse/hides.ts";
import { signedInProfileIdSnapshot } from "#lib/api/current-session.ts";
import { isProfileViewable, onProfileViewabilityChange } from "#lib/api/users/profile-viewability.ts";
import type { ViewerProfile } from "#lib/model/interest/views.ts";

const prefix = "open-grind:opened-view-profiles:v1:";
const maxEntries = 100;
const maxAge = 30 * 86400000;
const schema = z.array(z.object({
	profileId: z.number().int().positive(),
	openedAt: z.number().finite().nonnegative(),
}));
export type HistoryEntry = z.infer<typeof schema>[number];

export function normalizeViewHistory(rows: HistoryEntry[], now: number): HistoryEntry[] {
	const unique = new Map<number, HistoryEntry>();
	for (const { profileId, openedAt } of rows) {
		if (!Number.isSafeInteger(profileId) || profileId <= 0 ||
			!Number.isFinite(openedAt) || openedAt > now || now - openedAt > maxAge) continue;
		const previous = unique.get(profileId);
		if (!previous || previous.openedAt < openedAt) unique.set(profileId, { profileId, openedAt });
	}
	return [...unique.values()].sort((a, b) => b.openedAt - a.openedAt).slice(0, maxEntries);
}

function key() {
	const account = signedInProfileIdSnapshot();
	return account !== null && Number.isSafeInteger(account) && account > 0 ? prefix + account : null;
}

function read(k: string) {
	const raw = localStorage.getItem(k);
	if (!raw) return [];
	try {
		const parsed = schema.safeParse(JSON.parse(raw));
		return parsed.success ? normalizeViewHistory(parsed.data, Date.now()) : [];
	} catch { return []; }
}

function allowed(id: number) {
	return Number.isSafeInteger(id) && id > 0 && id !== signedInProfileIdSnapshot() && isProfileViewable(id);
}

export function openedVisitorHistory(): HistoryEntry[] {
	try {
		const k = key();
		return k ? read(k).filter(row => allowed(row.profileId)) : [];
	} catch { return []; }
}

// Use only the authenticated, parsed profiles array, never previews or websocket hints.
// Keep the existing storage format; openedAt now represents the last visible visit.
export async function rememberVisibleVisitors(
	profiles: ViewerProfile[],
	account: number | null,
	current: () => boolean,
): Promise<ViewerProfile[] | null> {
	const epoch = accountEpoch();
	const k = key();
	if (!k || account !== signedInProfileIdSnapshot() || !current()) return null;
	try {
		const [blocks, hides] = await Promise.all([getBlockedUsers(), getHiddenUsers()]);
		if (!current() || !isAccountEpochCurrent(epoch) || key() !== k) return null;
		const excluded = new Set([...blocks, ...hides].map(p => p.profileId));
		const visible = profiles.filter(p => p.isSecretAdmirer === false && allowed(p.profileId) && !excluded.has(p.profileId));
		const now = Date.now();
		const previous = read(k).filter(({ profileId }) => allowed(profileId) && !excluded.has(profileId));
		const removedAt = Number(localStorage.getItem(k + ":cutoff") ?? "0");
		const cutoff = now - removedAt > maxAge ? 0 : removedAt;
		const visits: HistoryEntry[] = [];
		for (const { profileId, lastViewed } of visible) {
			// A missing server time is stamped once. A refresh must not extend retention.
			const openedAt = lastViewed ?? previous.find(p => p.profileId === profileId)?.openedAt ??
				(cutoff === 0 ? now : 0);
			if (openedAt > cutoff) visits.push({ profileId, openedAt });
		}
		const rows = normalizeViewHistory([...previous, ...visits], now);
		localStorage.setItem(k, JSON.stringify(rows));
		return visible;
	} catch {
		// Never assume a failed block/hide lookup means an empty list.
		return null;
	}
}

function forget(profileId?: number, manual = false) {
	try {
		const k = key();
		if (!k) return false;
		const rows = profileId === undefined ? [] : read(k).filter(p => p.profileId !== profileId);
		// Don't silently undo Clear/Remove by importing the same snapshot on refresh.
		// A single cutoff suffices; never persist the IDs that the user removed.
		if (manual) localStorage.setItem(k + ":cutoff", String(Date.now()));
		localStorage.setItem(k, JSON.stringify(rows));
		return true;
	} catch { return false; }
}

export function removeOpenedVisitor(id: number) { return forget(id, true); }
export function clearOpenedVisitorHistory() { return forget(undefined, true); }

onProfileViewabilityChange(({ profileId, viewable }) => {
	if (!viewable) forget(profileId);
});
registerAccountCache({ reset: () => {
	try {
		for (const k of Object.keys(localStorage)) if (k.startsWith(prefix)) localStorage.removeItem(k);
	} catch { /* Storage unavailable. */ }
} });
