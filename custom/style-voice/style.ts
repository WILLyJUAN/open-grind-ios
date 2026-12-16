import { invoke } from "@tauri-apps/api/core";
import { writable } from "svelte/store";
import { currentPlatform } from "#lib/platform/os.ts";

export const STYLES = ["original", "classic-ios", "social"] as const;
export type AppStyle = (typeof STYLES)[number];
export const activeStyle = writable<AppStyle>("original");
const KEY = "open-grind:visual-style:v1";

export function normalizeStyle(value: unknown): AppStyle {
	return value === "classic-ios" || value === "social" ? value : "original";
}
export function storedStyle(): AppStyle {
	try { return normalizeStyle(localStorage.getItem(KEY)); } catch { return "original"; }
}
export function applyStyle(value: AppStyle) {
	if (typeof document === "undefined") return;
	activeStyle.set(value);
	if (value === "original") document.documentElement.removeAttribute("data-custom-style");
	else document.documentElement.dataset.customStyle = value;
	document.body.classList.toggle("dark", value !== "classic-ios");
	if (!__DEMO__ && currentPlatform() === "ios") {
		void invoke("voice_tool", { action: "theme", payload: { light: value === "classic-ios" } }).catch(() => {});
	}
}
export function selectStyle(value: AppStyle) {
	try { localStorage.setItem(KEY, value); } catch { /* Session only. */ }
	applyStyle(value);
}
