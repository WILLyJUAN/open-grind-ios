import { convertFileSrc, invoke } from "@tauri-apps/api/core";
import z from "zod";

import { currentPlatform } from "#lib/platform/os.ts";
import type { OpenedAlbum } from "./opened-albums.ts";

const itemSchema = z.object({
	profile: z.int().positive(),
	owner: z.int().positive(),
	album: z.int().positive(),
	item: z.int().positive(),
	video: z.boolean(),
	key: z.string().regex(/^[a-f0-9]{64}$/),
	saved: z.int().nonnegative(),
});

export type LocalItem = z.infer<typeof itemSchema> & { src: string };
export type LocalAlbum = {
	id: string;
	title: string;
	saved: number;
	items: LocalItem[];
};

// This module has no dependency on the album API. A saved URL identifies
// only the local object and can never be renewed into a remote address.
export async function listSaved(
	profile: number,
	history: OpenedAlbum[],
): Promise<LocalAlbum[]> {
	if (__DEMO__ || currentPlatform() !== "ios") return [];
	const files = itemSchema.array().parse(await invoke("saved_album_items"));
	const albums = new Map<string, LocalAlbum>();
	for (const file of files.sort((a, b) => b.saved - a.saved)) {
		if (file.profile !== profile || file.owner === profile) continue;
		const id = file.owner + "/" + file.album;
		let album = albums.get(id);
		if (!album) {
			const entry = history.find(
				(row) =>
					row.albumId === file.album &&
					(row.owner ?? row.cacheOwner) === file.owner,
			);
			album = {
				id,
				saved: file.saved,
				title: entry?.sender || "Album #" + file.album,
				items: [],
			};
			albums.set(id, album);
		}
		if (album.items.some((item) => item.item === file.item)) continue;
		album.items.push({
			...file,
			src: convertFileSrc("saved-" + file.key, "ogmedia"),
		});
	}
	for (const album of albums.values())
		album.items.sort((a, b) => a.item - b.item);
	return [...albums.values()];
}
