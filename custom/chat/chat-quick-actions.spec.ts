import { expect, test } from "@playwright/test";

import { installTauriShim } from "./support/app";
import { CHAT_MEDIA_HOST, serveImages } from "./support/media";

test.use({ viewport: { width: 390, height: 844 }, hasTouch: true });

test("chat attachments show the normal photo and skip the seeded one-time photo", async ({ page }) => {
	await serveImages(page, CHAT_MEDIA_HOST);
	await installTauriShim(page, { platform: "macos" });
	await page.goto("/chat/100002:123456000");
	const attachments = page.getByRole("button", { name: "Attachments", exact: true });
	await expect(attachments).toBeVisible({ timeout: 30000 });
	await expect(page.getByRole("button", { name: "Block user", exact: true })).toBeVisible();
	await expect(page.getByRole("button", { name: "Files", exact: true })).toHaveCount(0);
	await expect(page.getByRole("button", { name: "Expiring photo", exact: true })).toBeVisible();
	await attachments.click();
	const gallery = page.getByRole("dialog", { name: "Attachments" });
	await expect(gallery.getByRole("button", { name: "Photo", exact: true })).toHaveCount(1);
	await expect(gallery.getByRole("button", { name: "Expiring photo" })).toHaveCount(0);
	await gallery.getByRole("button", { name: "Photo", exact: true }).click();
	await expect(gallery.getByRole("button", { name: "Back to attachments" })).toBeVisible();
	await gallery.getByRole("button", { name: "Close", exact: true }).click();
	await expect(gallery).toBeHidden();
});

test("quick block is immediate by default", async ({ page }) => {
	await installTauriShim(page, { platform: "macos" });
	await page.goto("/chat/100001:123456000");
	await page.getByRole("button", { name: "Block user", exact: true }).click({ timeout: 30000 });
	await expect(page).toHaveURL(/\/chat$/);
	await expect(page.getByRole("alertdialog")).toHaveCount(0);
});

test("privacy settings offers optional quick-block confirmation", async ({ page }) => {
	await installTauriShim(page, { platform: "macos" });
	await page.goto("/settings/app/privacy");
	const confirmation = page.getByRole("switch", { name: "Confirm quick block" });
	await expect(confirmation).toBeEnabled();
	await expect(confirmation).not.toBeChecked();
	await confirmation.click();
	await expect(confirmation).toBeChecked();
});
