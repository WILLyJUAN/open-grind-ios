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

// One-time cleanup of data from the two removed optional features; never touch
// chat drafts, account credentials, translations or other storage.
export function removeRetiredPreferences(storage: Pick<Storage, "length" | "key" | "removeItem">) {
	const keys: string[] = [];
	for (let i = 0; i < storage.length; i++) {
		const key = storage.key(i);
		if (key && /^(?:swipe-profiles:v1:\d+|open-grind:opened-view-profiles:v1:\d+(?::cutoff)?)$/.test(key)) keys.push(key);
	}
	for (const key of keys) storage.removeItem(key);
}

// Event-driven foreground policy, with at most one low-frequency native check.
export function startPowerPolicy() {
	if (__DEMO__ || currentPlatform() !== "ios") return;
	let timer: ReturnType<typeof setTimeout> | undefined;
	let busy = false, alive = true;
	const refresh = async () => {
		if (!alive || document.hidden || busy) return;
		busy = true;
		try {
			const value = await invoke<{ constrained: boolean }>("voice_tool", { action: "power", payload: {} });
			if (alive && !document.hidden) document.documentElement.dataset.ogPowerConstrained = String(value.constrained === true);
		} catch { /* Native check is optional. */ }
		finally {
			busy = false;
			if (alive && !document.hidden) timer = setTimeout(refresh, 60000);
		}
	};
	const visibility = () => { clearTimeout(timer); if (!document.hidden) void refresh(); };
	document.addEventListener("visibilitychange", visibility);
	void refresh();
	return () => {
		alive = false;
		clearTimeout(timer);
		document.removeEventListener("visibilitychange", visibility);
		document.documentElement.removeAttribute("data-og-power-constrained");
	};
}
