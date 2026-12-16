import { describe, expect, it } from "vitest";
import { normalizeStyle, STYLES, removeRetiredPreferences } from "#lib/app-data/custom-style.ts";
import { formatVoiceTime, voiceContentType, MAX_RECORD_SECONDS } from "./voice-tools.ts";

describe("custom style and voice helpers", () => {
	it("keeps the original theme as the fallback", () => {
		expect(STYLES).toEqual(["original", "classic-ios", "social"]);
		expect(normalizeStyle(null)).toBe("original");
		expect(normalizeStyle("unknown")).toBe("original");
		expect(normalizeStyle("classic-ios")).toBe("classic-ios");
		expect(normalizeStyle("social")).toBe("social");
	});
	it("formats voice time and audio content types", () => {
		expect(formatVoiceTime(0)).toBe("0:00");
		expect(formatVoiceTime(61.8)).toBe("1:01");
		expect(formatVoiceTime(-1)).toBe("0:00");
		expect(MAX_RECORD_SECONDS).toBe(60);
		expect(voiceContentType("audio/aac")).toBe("audio/aac");
		expect(voiceContentType(null)).toBe("audio/mp4");
	});
});


it("removes only state from the two retired features", () => {
	const map = new Map([["swipe-profiles:v1:12", "a"], ["open-grind:opened-view-profiles:v1:12", "b"], ["open-grind:opened-view-profiles:v1:12:cutoff", "1"],
		["open-grind:visual-style:v1", "social"], ["open-grind:translate:v1:12:chat", "1"]]);
	removeRetiredPreferences({
		get length() { return map.size; },
		key: (i) => [...map.keys()][i] ?? null,
		removeItem: (key) => { map.delete(key); },
	});
	expect([...map.keys()]).toEqual(["open-grind:visual-style:v1", "open-grind:translate:v1:12:chat"]);
});
