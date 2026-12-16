"""V3: presentation only, preserve all existing media authorization and handlers."""
from pathlib import Path
import subprocess
import re
import sys
root = Path(sys.argv[1]).resolve()
here = Path(__file__).resolve().parent
chat = root / "src/routes/(protected)/chat/[conversationId]"
changes = {}

def read(p):
    return changes[p] if p in changes else p.read_text(encoding="utf-8")

def edit(p, old, new):
    s = read(p)
    if s.count(old) != 1:
        raise ValueError(f"V3 anchor {p.name}: {old[:110]!r}")
    changes[p] = s.replace(old, new, 1)

# Direct buttons use the real existing attachment drawer with its existing tabs.
c = chat / "message-composer"
sheets = c / "composer-sheets-state.svelte.ts"
edit(sheets, 'import { createContext } from "svelte";', 'import { createContext } from "svelte";\nimport type { Tab } from "./attachments/tabs";')
edit(sheets, '#composer = $state.raw', '#attachmentTab = $state<Tab>("media");\n\tget attachmentTab(): Tab { return this.#attachmentTab; }\n\t#composer = $state.raw')
edit(sheets, '''		open,
	}: {
		conversationId: string;
		sheet: ComposerSheet;
		open: boolean;''', '''		open,
		attachmentTab = "media",
	}: {
		conversationId: string;
		sheet: ComposerSheet;
		open: boolean;
		attachmentTab?: Tab;''')
edit(sheets, 'if (open) {\n\t\t\tthis.#focusedAtOpen', 'if (open) {\n\t\t\tif (sheet === "attachments") this.#attachmentTab = attachmentTab;\n\t\t\tthis.#focusedAtOpen')
menu = c / "attachments/ComposerAttachmentsMenu.svelte"
edit(menu, '''		onCloseAutoFocus,
	}: { open: boolean; onCloseAutoFocus?: (event: Event) => void }''', '''		onCloseAutoFocus,
		initialTab = "media",
	}: { open: boolean; onCloseAutoFocus?: (event: Event) => void; initialTab?: Tab }''')
edit(menu, 'if (open) {\n\t\t\tconst geohash', 'if (open) {\n\t\t\tselectedTab = untrack(() => initialTab);\n\t\t\tconst geohash')
edit(c / "ComposerSheets.svelte", '<ComposerAttachmentsMenu\n', '<ComposerAttachmentsMenu\n\t\tinitialTab={sheets.attachmentTab}\n')

composer = c / "MessageComposer.svelte"
edit(composer, '<script lang="ts">', '''<script lang="ts">
	import ImageIcon from "phosphor-svelte/lib/ImageIcon";
	import ImagesIcon from "phosphor-svelte/lib/ImagesIcon";''')
edit(composer, '''	{#key conversationId}
		<DraftTranslation bind:value={textContent} disabled={disabled || sendingText} />
	{/key}''', '''	{#if $activeStyle === "original"}
		{#key conversationId}
			<DraftTranslation bind:value={textContent} disabled={disabled || sendingText} />
		{/key}
	{/if}''')
edit(composer, '{#snippet sendOrRecord()}', '''{#snippet translationControl()}
	{#key conversationId}
		<DraftTranslation compact bind:value={textContent} disabled={disabled || sendingText} />
	{/key}
{/snippet}
{#snippet mediaTools()}
	{#if textContent === ""}
		<button type="button" data-og-direct-media aria-label={t("chat.composer.attachments.tabs.media")}
			{disabled} onclick={() => sheets.setOpen({ conversationId, sheet: "attachments", open: true, attachmentTab: "media" })}>
			<ImageIcon size={23} />
		</button>
		<button type="button" data-og-direct-media aria-label={t("chat.composer.attachments.tabs.albums")}
			{disabled} onclick={() => sheets.setOpen({ conversationId, sheet: "attachments", open: true, attachmentTab: "albums" })}>
			<ImagesIcon size={23} />
		</button>
	{/if}
{/snippet}
{#snippet sendOrRecord()}''')
edit(composer, '''<div data-og-composer="classic-ios">
			<div data-og-composer-tool="attach">{@render attachments()}</div>
			<div data-og-composer-tool="sticker">{@render stickers()}</div>
			<div data-og-composer-field>
				{@render field()}
				<div data-og-composer-tool="send">''', '''<div data-og-composer="classic-ios">
			<div data-og-composer-tool="attach">{@render attachments()}</div>
			<div data-og-composer-tool="sticker">{@render stickers()}</div>
			<div data-og-composer-field>
				{@render field()}
				{@render translationControl()}
				<div data-og-composer-tool="send">''')
edit(composer, '''<div data-og-composer="social">
			<div data-og-composer-tool="attach">{@render attachments()}</div>
			<div data-og-composer-field>
				{@render field()}
				<div data-og-composer-tool="sticker">{@render stickers()}</div>
				<div data-og-composer-tool="send">''', '''<div data-og-composer="social">
			<div data-og-composer-tool="attach">{@render attachments()}</div>
			<div data-og-composer-field>
				{@render field()}
				{@render mediaTools()}
				{@render translationControl()}
				<div data-og-composer-tool="send">''')
# Preserve the sticker action in both empty and nonempty drafts.
edit(composer, '''{@render mediaTools()}
				{@render translationControl()}''', '''{@render mediaTools()}
				<div data-og-composer-tool="sticker">{@render stickers()}</div>
				{@render translationControl()}''')

nav = chat / "conversation-nav-bar/ConversationNavBar.svelte"
s = read(nav)
pos = s.index('<nav data-og-chat-header')
tail = s[pos:]
if tail.count('<TranslationSwitch />') != 1:
    raise ValueError("V3 alternate translation button anchor")
changes[nav] = s[:pos] + re.sub(r'(?m)^[ \t]*<TranslationSwitch />[ \t]*\n', '', tail, count=1)

# Real delivery/read status goes inside Social text bubbles, not a simulated overlay.
m = chat / "messages/message"
message = m / "Message.svelte"
edit(message, '<script lang="ts">', '<script lang="ts">\n\timport { activeStyle } from "#lib/app-data/custom-style.ts";')
edit(message, '{#snippet content(clone?: boolean)}', '''{#snippet socialStatus()}
	<span id={statusId} data-og-inline-meta>
		{#if status === "pending"}{t("chat.message.status.sending")}
		{:else if status === "error"}<span class="text-destructive">{t("chat.message.status.notSent")}</span>
		{:else}
			{time}
			{#if isOut && isRead !== null}
				<span aria-label={isRead ? t("chat.message.status.readAt", { time }) : t("chat.message.status.sentAt", { time })}>{isRead ? "✓✓" : "✓"}</span>
			{/if}
		{/if}
	</span>
{/snippet}
{#snippet content(clone?: boolean)}''')
edit(message, '<MessageWrapper\n\t\t{peerMediaHash}', '''<MessageWrapper
		inlineStatus={$activeStyle === "social" && message.type === "Text" && !clone ? socialStatus : undefined}
		{peerMediaHash}''')
edit(message, '''	{#if lastInStack}
		<span
			id={statusId}''', '''	{#if lastInStack && !($activeStyle === "social" && message.type === "Text")}
		<span
			id={statusId}''')
wrapper = m / "MessageWrapper.svelte"
edit(wrapper, 'peerMediaHash = null,\n\t\tclone', 'peerMediaHash = null,\n\t\tinlineStatus,\n\t\tclone')
edit(wrapper, 'peerMediaHash?: string | null;\n\t\tclone?', 'peerMediaHash?: string | null;\n\t\tinlineStatus?: Snippet;\n\t\tclone?')
edit(wrapper, 'adornments: clone ? undefined : adornments,', 'adornments: clone ? undefined : adornments,\n\t\tinlineStatus: clone ? undefined : inlineStatus,')
edit(m / "context.ts", 'adornments?: Snippet;', 'adornments?: Snippet;\n\t\t\tinlineStatus?: Snippet;')
bubble = m / "MessageBubble.svelte"
edit(bubble, 'const { clone, adornments } = $derived', 'const { clone, adornments, inlineStatus } = $derived')
edit(bubble, 'data-slot="message-bubble"', 'data-slot="message-bubble"\n\tdata-og-inline={inlineStatus !== undefined}')
edit(bubble, '{@render children()}\n\t{@render adornments?.()}', '{@render children()}\n\t{@render inlineStatus?.()}\n\t{@render adornments?.()}')

# A card uses only the already-authorized cover and media types. No extra
# album request, invented item count, or exposure of covered/expired media.
album = m / "AlbumMessage.svelte"
edit(album, '<AlbumPreview\n', '<AlbumPreview\n\t\tchatCard\n')
preview = root / "src/lib/components/album/AlbumPreview.svelte"
edit(preview, '<script lang="ts">', '''<script lang="ts">
	import { activeStyle } from "#lib/app-data/custom-style.ts";
	import { getLocale } from "#lib/i18n/index.ts";''')
edit(preview, 'let {\n\t\talbumId,', 'let {\n\t\tchatCard = false,\n\t\talbumId,')
edit(preview, '\t\talbumId: number;', '\t\tchatCard?: boolean;\n\t\talbumId: number;')
edit(preview, '{#snippet content()}\n\t<MediaImage', '''{#snippet content()}
	{#if chatCard && $activeStyle === "social"}
		<div data-og-album-heading>
			<ImagesIcon size={23} />
			<span>{getLocale().startsWith("ru") ? "Альбом" : getLocale().startsWith("es") ? "Álbum" : "Album"}</span>
		</div>
	{/if}
	<div data-og-album-cover class={chatCard && $activeStyle === "social" ? "relative" : "contents"}>
	<MediaImage
		loading="lazy"''')
edit(preview, '\n{/snippet}\n\n{#if covered}', '\n\t</div>\n{/snippet}\n\n{#if covered}')
s = read(preview)
if s.count('data-slot="album-preview"') != 2:
    raise ValueError("V3 album preview root")
changes[preview] = s.replace('data-slot="album-preview"', 'data-slot="album-preview"\n\t\tdata-og-chat-album={chatCard && $activeStyle === "social"}')
# Only set asynchronous image decoding. Existing visibility/slot limits remain.
img = root / "src/lib/components/shared/MediaImage.svelte"
edit(img, '\t\t{loading}\n\t\tuse:loadWhenVisible', '\t\t{loading}\n\t\tdecoding="async"\n\t\tuse:loadWhenVisible')

# A single observer for measured off-screen rows, keeping all message IDs,
# focus/keyboard navigation, read receipts, and original row heights.
lst = chat / "messages/MessagesList.svelte"
edit(lst, '<script lang="ts">', '<script lang="ts">\n\timport { attachTimelineWindow } from "./timeline-window.ts";')
edit(lst, '{@attach roving.container}>', '{@attach roving.container} {@attach attachTimelineWindow}>')
changes[chat / "messages/timeline-window.ts"] = (here / "timeline-window.ts").read_text(encoding="utf-8")
for path, source in changes.items():
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source, encoding="utf-8", newline="\n")
subprocess.run(["git", "-C", str(root), "add", "--", *[str(p.relative_to(root)) for p in changes]], check=True)
print("Applied V3 timeline, album presentation, functional composer shortcuts and offscreen rendering.")
