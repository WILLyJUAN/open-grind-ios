import { writeText } from "@tauri-apps/plugin-clipboard-manager";
import type { ApiResponseMessage } from "#lib/model/messaging/messages.ts";
import { albumDuration, isAlbumShare } from "./album-cache.ts";

// Report time relative to receipt, so two attempts can be compared without
// disclosing when anyone sent a message or viewed an album.
function relativeTime(value: number | null | undefined, now: number) {
	if (value === undefined) return "missing";
	if (value === null) return "null";
	if (value === 0) return "0";
	if (!Number.isSafeInteger(value)) return "invalid";
	const seconds = Math.round((value - now) / 1000);
	return (seconds > 0 ? "+" : "") + seconds + "s";
}

const durations = new Set(["INDEFINITE", "TEN_MINUTES", "ONE_HOUR", "ONE_DAY", "ONCE", "UNKNOWN"]);

// One instance per Save tap. Never retain responses, IDs, URLs or error text.
export class AlbumSaveDebug {
	private readonly lines = ["Album Save v1 · times relative to response"];

	step(label: "Check" | "Read message" | "Refresh" | "No unique match" | "Message mismatch"
		| "Load album" | "Queue" | "Recheck" | "Write" | "Recheck failed"
		| "Request failed" | "Already queued" | "Stopped") {
		this.lines.push(label);
	}

	message(message: ApiResponseMessage, ref: { albumId: number; owner: number }) {
		if (message.unsent) { this.lines.push("Withdrawn"); return; }
		if (!isAlbumShare(message)) {
			this.lines.push(message.type === "Unknown" ? "Unknown message" : "Not an album");
			return;
		}
		const now = Date.now();
		const b = message.body;
		const type = b.expirationType;
		const period = type === undefined ? "missing" : type === null ? "null"
			: durations.has(type) ? type : "other";
		const owner = b.ownerProfileId == null ? "missing" : b.ownerProfileId === ref.owner ? "match" : "mismatch";
		this.lines.push(
			`${message.type} · ${albumDuration(message)}`,
			`expirationType=${period}`,
			`expiresAt=${relativeTime(b.expiresAt, now)}`,
			`viewableUntil=${relativeTime(b.viewableUntil, now)}`,
			`viewable=${!!b.isViewable} owner=${owner} album=${b.albumId === ref.albumId ? "match" : "mismatch"}`,
		);
	}

	decision(result: "ok" | "unverified" | "locked" | "timed" | "once" | "unknown") {
		this.lines.push("Access = " + result);
	}

	media(ready: number, eligible: number) {
		this.lines.push(`Ready=${ready} eligible=${eligible}`);
	}

	writeFailure(error: unknown) {
		const code = typeof error === "string" && ["tag", "account", "range", "download", "storage"].includes(error)
			? error : "unknown";
		this.lines.push("Write failed = " + code);
	}

	finish(saved: number, failed: number) {
		this.lines.push(`Saved=${saved} failed=${failed}`);
	}

	report() { return this.lines.join("\n"); }
}

export function createSavePanel(host: HTMLElement, active: () => boolean) {
	const panel = document.createElement("section");
	panel.setAttribute("data-pswp-interactive", "");
	panel.setAttribute("aria-label", "Album save diagnostics");
	panel.style.cssText = "position:absolute;top:calc(env(safe-area-inset-top,0px) + 60px);right:12px;width:min(370px,calc(100% - 24px));max-height:calc(100% - 100px - env(safe-area-inset-top,0px) - env(safe-area-inset-bottom,0px));overflow:auto;box-sizing:border-box;padding:14px;border-radius:14px;background:#202023;color:white;font:14px/1.4 system-ui;pointer-events:auto;touch-action:pan-y;z-index:100";
	const summary = document.createElement("div");
	summary.setAttribute("role", "status");
	const details = document.createElement("div");
	const report = document.createElement("pre");
	report.style.cssText = "margin:10px 0;white-space:pre-wrap;overflow-wrap:anywhere;color:#e3e3e8;font:12px/1.4 ui-monospace,monospace;user-select:text;-webkit-user-select:text";
	const copy = document.createElement("button");
	const close = document.createElement("button");
	for (const button of [copy, close]) {
		button.type = "button";
		button.style.cssText = "min-height:44px;border:0;background:#39393e;color:white;padding:0 14px;border-radius:10px;margin-right:8px";
	}
	copy.style.background = "#ffcf35";
	copy.style.color = "#131313";
	close.textContent = "Close";
	details.append(report, copy, close);
	panel.append(summary, details);
	panel.hidden = true;
	host.append(panel);
	for (const name of ["pointerdown", "click", "dblclick"]) {
		panel.addEventListener(name, (event) => event.stopPropagation());
	}
	let revision = 0;
	function clear() {
		revision++;
		panel.hidden = true;
		summary.textContent = report.textContent = "";
	}
	close.onclick = clear;
	copy.onclick = async () => {
		if (!active() || !report.textContent) return;
		const attempt = revision;
		try {
			await writeText(report.textContent);
			if (revision === attempt) copy.textContent = "Copied";
		} catch {
			if (revision === attempt) copy.textContent = "Select text to copy";
		}
	};
	return {
		show(message: string, debug?: AlbumSaveDebug) {
			clear();
			if (!message || !active()) return;
			summary.textContent = message;
			details.hidden = !debug;
			copy.textContent = "Copy debug";
			report.textContent = debug?.report() ?? "";
			panel.hidden = false;
			panel.scrollTop = 0;
		},
		destroy() { clear(); panel.remove(); },
	};
}
