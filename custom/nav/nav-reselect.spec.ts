import { expect, type Locator, type Page, test } from "@playwright/test";

import {
	FIRST_ROUTE_COMPILE_MS,
	historyDepth,
	installTauriShim,
	openGrid,
} from "./support/app";
import { serveDemoImages } from "./support/media";

test.describe.configure({ timeout: 180_000 });
test.use({ viewport: { width: 390, height: 844 }, hasTouch: true });

test.beforeEach(async ({ context, page }) => {
	await context.route("**/*", (route) => {
		const host = new URL(route.request().url()).hostname;
		return ["127.0.0.1", "localhost", "[::1]"].includes(host)
			? route.continue()
			: route.abort();
	});
	await serveDemoImages(context);
	await installTauriShim(page, { platform: "macos" });
});

async function retap(page: Page, list: Locator, path: "/" | "/chat") {
	const original = page.url();
	const depth = await historyDepth(page);
	await expect
		.poll(() =>
			list.evaluate((el) => {
				el.scrollTop = 600;
				return el.scrollTop;
			}),
		)
		.toBeGreaterThan(50);
	await page.locator('[data-slot="navbar"] a[href="' + path + '"]').tap();
	await expect.poll(() => list.evaluate((el) => el.scrollTop)).toBe(0);
	expect(page.url()).toBe(original);
	expect(await historyDepth(page)).toBe(depth);
}

test("Browse has a compact location and filters header; retap reveals it", async ({
	page,
}) => {
	await openGrid(page);
	const header = page.locator("[data-fixed-header]").first();
	const grid = page.locator('[data-slot="grid-scroller"]');
	await expect(header).toBeVisible();
	await expect(header.getByText("Browse", { exact: true })).toHaveCount(0);
	await expect(page.locator('a[href="/received-albums"]')).toHaveCount(0);
	await expect(header.getByRole("toolbar")).toBeVisible();
	await expect(grid.locator('a[href^="/profile/"]').first()).toBeVisible();
	const headerBottom = await header.evaluate(
		(el) => el.getBoundingClientRect().bottom,
	);
	const contentTop = await grid
		.locator('[data-slot="grid-cells"]')
		.first()
		.evaluate((el) => el.getBoundingClientRect().top);
	expect(contentTop - headerBottom).toBeGreaterThanOrEqual(-1);
	expect(contentTop - headerBottom).toBeLessThan(24);
	await retap(page, grid, "/");
	await expect(header).toBeVisible();
	await expect(header.getByRole("toolbar")).toBeVisible();
});

for (const width of [390, 1024]) {
	test(
		"Inbox retaps scroll only its list and Albums opens (" + width + "px)",
		async ({ page }) => {
			await page.setViewportSize({ width, height: 740 });
			await page.emulateMedia({
				reducedMotion: width === 1024 ? "reduce" : "no-preference",
			});
			await page.goto("/chat");
			const list = page.locator('[data-slot="conversations-scroller"]');
			await expect(list.locator('a[href^="/chat/"]').first()).toBeVisible(
				{ timeout: FIRST_ROUTE_COMPILE_MS },
			);
			const albums = page.locator('a[href="/received-albums"]');
			await expect(albums).toHaveCount(1);
			await expect(albums).toBeVisible();
			await retap(page, list, "/chat");
			await albums.tap();
			await expect(page).toHaveURL(/\/received-albums$/, {
				timeout: 30_000,
			});
		},
	);
}
