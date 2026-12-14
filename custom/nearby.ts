/** Local display only; no inference of absent distances. */
export type NearbyProfile = { id: number; type: "lazy" | "rendered"; distance?: number | null };
export function knownDistance(profile: NearbyProfile): number | null {
    const value = profile.type === "rendered" ? profile.distance : null;
    return typeof value === "number" && Number.isFinite(value) && value >= 0 ? value : null;
}
export function sortNearest<T extends NearbyProfile>(items: readonly T[]): T[] {
    return [...items].sort((a, b) => {
        const x = knownDistance(a) ?? Infinity;
        const y = knownDistance(b) ?? Infinity;
        return x === y ? 0 : x - y;
    });
}
export function filterNearby<T extends NearbyProfile>(items: readonly T[], maxMetres: number | null, includeUnknown: boolean): T[] {
    return items.filter((item) => {
        if (item.type === "lazy") return true;
        const distance = knownDistance(item);
        return distance === null ? includeUnknown : maxMetres === null || distance <= maxMetres;
    });
}
export function preserveOrder<T extends NearbyProfile>(previous: readonly T[], refreshed: readonly T[]): T[] {
    const byId = new Map(refreshed.map((item) => [item.id, item]));
    const result: T[] = [];
    for (const old of previous) {
        const current = byId.get(old.id);
        if (current !== undefined) { result.push(current); byId.delete(old.id); }
    }
    return [...result, ...sortNearest([...byId.values()])];
}
