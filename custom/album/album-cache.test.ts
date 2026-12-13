import { describe, expect, it, vi } from "vitest";

import type { AlbumContentResponse } from "#lib/api/messaging/albums.ts";
import type { ApiResponseMessage } from "#lib/model/messaging/messages.ts";
import { albumMediaUrl, persistentOwner } from "./album-cache.ts";

vi.mock("#lib/api/current-session.ts", () => ({
	signedInProfileIdSnapshot: () => 42,
}));
vi.mock("#lib/platform/os.ts", () => ({ currentPlatform: () => "ios" }));

const body = {
	ownerProfileId: 5,
	expiresAt: null,
	isViewable: true,
	expirationType: "INDEFINITE",
};
const message = { type: "Album", senderId: 5, unsent: false, body };
const album = {
	albumId: 8,
	profileId: 5,
	albumViewable: true,
} as AlbumContentResponse;
const src = "ogmedia://localhost/ifoo";
const item = {
	contentId: 15,
	contentType: "image/jpeg",
	url: "https://example.invalid/5",
	processing: false,
} as AlbumContentResponse["content"][number];

describe("received album cache", () => {
	it("only opts in indefinite incoming albums", () => {
		expect(persistentOwner(message as ApiResponseMessage)).toBe(5);
		for (const variant of [
			{ type: "ExpiringAlbum" },
			{ type: "ExpiringAlbumV2" },
			{ unsent: true },
			{ senderId: 42 },
			{ senderId: 7 },
			...[
				{ expiresAt: 9999999999999 },
				{ viewableUntil: 9999999999999 },
				{ isViewable: false },
				{ expirationType: null },
				{ expirationType: "ONCE" },
				{ expirationType: "ONE_DAY" },
				{ ownerProfileId: 42 },
			].map((fields) => ({ body: { ...body, ...fields } })),
		])
			expect(
				persistentOwner({ ...message, ...variant } as ApiResponseMessage),
			).toBeUndefined();
	});

	it("marks photos and videos only on the local proxy", () => {
		for (const contentType of ["image/jpeg", "video/mp4"]) {
			expect(albumMediaUrl(src, album, { ...item, contentType }, 5)).toBe(
				src + "?album=42.5.8.15",
			);
		}
		expect(albumMediaUrl(src, album, item)).toBe(src);
		expect(albumMediaUrl(src, album, item, 6)).toBe(src);
		expect(
			albumMediaUrl(src, { ...album, albumViewable: false }, item, 5),
		).toBe(src);
		for (const change of [
			{ processing: true },
			{ url: "" },
			{ remainingViews: 1 },
			{ remainingViews: 0 },
		]) {
			expect(albumMediaUrl(src, album, { ...item, ...change }, 5)).toBe(src);
		}
		expect(albumMediaUrl(item.url, album, item, 5)).toBe(item.url);
	});
});
