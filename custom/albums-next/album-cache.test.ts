import { describe, expect, it, vi } from "vitest";

import type { AlbumContentResponse } from "#lib/api/messaging/albums.ts";
import { albumPhotoRenewal, loadAlbumSlides, openAlbumLightbox } from "#lib/components/album/album-lightbox.ts";
import {
	apiResponseMessageSchema,
	type ApiResponseMessage,
} from "#lib/model/messaging/messages.ts";
import {
	albumMediaUrl,
	persistentOwner,
	lastAlbumAttempt,
} from "./album-cache.ts";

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
	it("opts in every incoming album type except locked, own, or mismatched", () => {
		expect(persistentOwner(message as ApiResponseMessage)).toBe(5);
		for (const variant of [
			{ type: "ExpiringAlbum", body: { ...body, expirationType: null } },
			{ type: "ExpiringAlbumV2", body: { ...body, expirationType: "ONCE" } },
			...[
				{ expiresAt: 9999999999999 },
				{ viewableUntil: 9999999999999 },
				{ expirationType: "UNKNOWN" },
				{ expirationType: "ONCE" },
				{ expirationType: "ONE_DAY" },
				{ ownerProfileId: null },
			].map((fields) => ({ body: { ...body, ...fields } })),
		])
			expect(
				persistentOwner({ ...message, ...variant } as ApiResponseMessage),
			).toBe(5);
		for (const variant of [
			{ unsent: true },
			{ senderId: 42 },
			{ senderId: 7 },
			...[{ isViewable: false }, { ownerProfileId: 42 }].map((fields) => ({
				body: { ...body, ...fields },
			})),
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
			expect(
				albumMediaUrl(
					src,
					album,
					{ ...item, contentType, remainingViews: -1 },
					5,
				),
			).toBe(src + "?album=42.5.8.15");
		}
		expect(albumMediaUrl(src, album, item)).toBe(src);
		expect(albumMediaUrl(src, album, item, 6)).toBe(src);
		expect(
			albumMediaUrl(src, { ...album, albumViewable: false }, item, 5),
		).toBe(src);
		for (const change of [
			{ processing: true },
			{ url: "" },
		]) {
			expect(albumMediaUrl(src, album, { ...item, ...change }, 5)).toBe(src);
		}
		for (const remainingViews of [1, 0, -1, -2]) {
			expect(
				albumMediaUrl(src, album, { ...item, remainingViews }, 5),
			).toBe(src + "?album=42.5.8.15");
		}
		expect(albumMediaUrl(item.url, album, item, 5)).toBe(item.url);
	});
});

import { listSaved } from "./offline-albums.ts";
import {
	openedAlbums,
	rememberShares,
	clearOpenedAlbums,
} from "./opened-albums.ts";

const native = vi.hoisted(() => ({ invoke: vi.fn() }));
const api = vi.hoisted(() => ({ getAlbumContent: vi.fn() }));
vi.mock("#lib/api/messaging/albums.ts", () => api);
const viewer = vi.hoisted(() => ({
	openLightbox: vi.fn(),
	applyPhotoSwipeComponent: vi.fn(),
}));
vi.mock("#lib/util/photoswipe/index.ts", () => viewer);
vi.mock("#lib/util/photoswipe/reply.ts", () => ({}));
vi.mock("@tauri-apps/api/core", () => ({
	invoke: native.invoke,
	convertFileSrc: (path: string, scheme: string) =>
		scheme + "://localhost/" + path,
}));

describe("device gallery", () => {
	it("keeps the last opened share first after a scan and confirms the loaded photo locally", async () => {
		clearOpenedAlbums();
		native.invoke.mockClear();
		const share = apiResponseMessageSchema.parse({
			...message,
			conversationId: "thread",
			messageId: "old",
			timestamp: 100,
			body: {
				...body,
				expirationType: 0,
				albumId: 8,
				hasUnseenContent: false,
				coverUrl: null,
				hasVideo: false,
				hasPhoto: true,
			},
		});
		rememberShares([share], "Sender", 300);
		rememberShares(
			[share, { ...share, messageId: "new", timestamp: 200 }],
			"Profile",
		);
		expect(openedAlbums()[0]).toMatchObject({
			messageId: "old",
			openedAt: 300,
			sender: "Sender",
			kind: "normal",
		});
		const cacheOwner = persistentOwner(share);
		api.getAlbumContent.mockResolvedValueOnce({
			...album,
			content: [{ ...item, contentType: "PHOTO", remainingViews: -1 }],
		});
		const slides = await loadAlbumSlides(8, cacheOwner);
		const on = vi.fn();
		viewer.openLightbox.mockImplementationOnce(({ configure }) =>
			configure({ on }),
		);
		await openAlbumLightbox({
			albumId: 8,
			slides,
			cacheOwner,
			signal: new AbortController().signal,
			onClosed: vi.fn(),
		});
		const loaded = on.mock.calls.find(([name]) => name === "loadComplete")?.[1];
		loaded({ content: { index: 0 }, isError: true });
		expect(native.invoke).not.toHaveBeenCalled();
		native.invoke.mockRejectedValueOnce("write");
		loaded({ content: { index: 0 } });
		expect((await lastAlbumAttempt())?.status).toContain("storage");
		expect(native.invoke).toHaveBeenCalledExactlyOnceWith(
			"confirm_album_photo",
			{ src: slides[0]?.url },
		);
		native.invoke.mockResolvedValueOnce(undefined);
		loaded({ content: { index: 0 } });
		expect((await lastAlbumAttempt())?.saved).toBe(true);
		native.invoke.mockClear();
	});

	it("marks received photos even after the viewer renews an expired URL", async () => {
		const photo = { ...item, remainingViews: -1, coverUrl: null };
		api.getAlbumContent
			.mockResolvedValueOnce({ ...album, content: [photo] })
			.mockResolvedValueOnce({
				...album,
				content: [{ ...photo, url: photo.url + "?renewed" }],
			});
		const slides = await loadAlbumSlides(8, 5);
		const items = slides.map(({ url }) => ({ src: url }));
		const original = items[0]?.src;
		expect(original).toMatch(/\?album=42\.5\.8\.15$/);
		native.invoke.mockResolvedValueOnce({
			kind: "status",
			status: 403,
			host: "example.invalid",
			phase: null,
			signatureExpired: true,
		});
		const renew = albumPhotoRenewal({
			albumId: 8,
			slides,
			items,
			cacheOwner: 5,
		});
		await renew({ index: 0, refresh: vi.fn() });
		expect(items[0]?.src).not.toBe(original);
		expect(items[0]?.src).toMatch(/\?album=42\.5\.8\.15$/);
		native.invoke.mockClear();
	});

	it.each([null, undefined, "INDEFINITE", 0, 1, 2, 3, 4, 5, "ONCE", "ONE_DAY", "UNRECOGNIZED_LIMIT"] as const)(
		"handles expirationType %s from the message API",
		(expirationType) => {
			clearOpenedAlbums();
			const share = apiResponseMessageSchema.parse({
				...message,
				conversationId: "thread",
				messageId: "share",
				timestamp: 1710000000000,
				body: {
					...body,
					expirationType,
					albumId: 8,
					hasUnseenContent: false,
					coverUrl: null,
					hasVideo: false,
					hasPhoto: true,
				},
			});
			rememberShares([share], "User");
			expect(openedAlbums()).toHaveLength(1);
			if (expirationType === 1) expect(openedAlbums()[0]?.kind).toBe("once");
			expect(openedAlbums()[0]?.cacheOwner).toBe(5);
			const restored = apiResponseMessageSchema.parse(
				JSON.parse(JSON.stringify(share)),
			);
			expect(albumMediaUrl(src, album, item, persistentOwner(restored))).toBe(
				src + "?album=42.5.8.15",
			);
		},
	);

	it("groups only complete local files for this account, without album API calls", async () => {
		const file = {
			profile: 42,
			owner: 5,
			album: 8,
			item: 1,
			saved: 100,
			video: false,
			key: "a".repeat(64),
		};
		native.invoke.mockResolvedValueOnce([
			file,
			{ ...file, item: 2, video: true, key: "b".repeat(64) },
			{ ...file, saved: 20 },
			{ ...file, profile: 9, album: 15 },
		]);
		const albums = await listSaved(42, []);
		expect(native.invoke).toHaveBeenCalledExactlyOnceWith("saved_album_items");
		expect(albums).toHaveLength(1);
		expect(albums[0]?.items.map((item) => item.src)).toEqual([
			"ogmedia://localhost/saved-" + "a".repeat(64),
			"ogmedia://localhost/saved-" + "b".repeat(64),
		]);
	});

	it("keeps one-time shares on disk and stores no signed URLs", () => {
		clearOpenedAlbums();
		const once = {
			...message,
			type: "ExpiringAlbumV2",
			conversationId: "thread",
			messageId: "id",
			timestamp: 200,
			body: {
				...body,
				albumId: 123,
				expirationType: "ONCE",
				coverUrl: "https://example.invalid/?Signature=private",
			},
		} as ApiResponseMessage;
		rememberShares([once, once], "User");
		expect(openedAlbums()).toHaveLength(1);
		expect(openedAlbums()[0]?.kind).toBe("once");
		expect(openedAlbums()[0]?.cacheOwner).toBe(5);
		expect(JSON.stringify(localStorage)).not.toContain("Signature=private");
		rememberShares([{ ...once, unsent: true } as ApiResponseMessage], "User");
		expect(openedAlbums()).toEqual([]);
	});
});
