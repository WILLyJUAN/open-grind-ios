"""Apply the chat-only UI and register its iOS Translation framework bridge."""
from pathlib import Path
import subprocess
import sys

here = Path(__file__).resolve().parent
root = Path(sys.argv[1]).resolve()
chat = root / "src/routes/(protected)/chat/[conversationId]"
native = root / "src-tauri"
apple = native / "gen/apple"
changes = {}


def edit(path, before, after):
    text = changes[path] if path in changes else path.read_text(encoding="utf-8")
    if text.count(before) != 1 or after in text:
        raise ValueError(f"Unexpected translation patch target {path}: {before}")
    changes[path] = text.replace(before, after)


def copy(path):
    changes[path] = (here / path.name).read_text(encoding="utf-8")


for source in here.iterdir():
    if source.suffix in {".svelte", ".ts"}:
        copy(chat / "translation" / source.name)

screen = chat / "ConversationScreen.svelte"
edit(screen, 'import { untrack } from "svelte";', '''import { untrack } from "svelte";
	import { provideTranslation, translatorFor } from "./translation/chat-translation.svelte.ts";''')
edit(screen, "let composerHeight = $state(0);", '''const translator = $derived(
		translatorFor(conversationState.ourProfileId, conversationState.conversationId,
			() => conversationState.messages),
	);
	provideTranslation(() => translator);
	$effect(() => {
		const current = translator;
		const visibility = () => current?.setForeground(!document.hidden);
		visibility();
		document.addEventListener("visibilitychange", visibility);
		return () => { document.removeEventListener("visibilitychange", visibility); current?.clear(); };
	});

	let composerHeight = $state(0);''')

nav = chat / "conversation-nav-bar/ConversationNavBar.svelte"
edit(nav, '<script lang="ts">', '''<script lang="ts">
	import TranslationSwitch from "../translation/TranslationSwitch.svelte";''')
edit(nav, '<ChatQuickActions state=', '''<TranslationSwitch />
				<ChatQuickActions state=''')

edit(chat / "messages/message/Message.svelte", '<TextMessage message={message.body} />',
     '<TextMessage message={message.body} messageId={message.messageId} />')
bubble = chat / "messages/message/TextMessage.svelte"
edit(bubble, 'let { message }: { message: TextMessage["body"] }',
     'let { message, messageId }: { message: TextMessage["body"]; messageId?: string }')
edit(bubble, '<script lang="ts">', '''<script lang="ts">
	import IncomingTranslation from "../../translation/IncomingTranslation.svelte";
	import { getMessageContext } from "./context";
	const details = getMessageContext();''')
edit(bubble, '''	<span class="wrap-anywhere whitespace-pre-wrap" translate="no"
		>{message.text}</span
	>''', '''	{#if details().isOut}
		<span class="wrap-anywhere whitespace-pre-wrap" translate="no">{message.text}</span>
	{:else}
		<IncomingTranslation text={message.text} {messageId} />
	{/if}''')

composer = chat / "message-composer/MessageComposer.svelte"
edit(composer, '<script lang="ts">', '''<script lang="ts">
	import DraftTranslation from "../translation/DraftTranslation.svelte";
	import { useTranslation } from "../translation/chat-translation.svelte.ts";''')
edit(composer, '\t{#if replyTo}', '''	{#key conversationId}
		<DraftTranslation bind:value={textContent} disabled={disabled || sendingText} />
	{/key}
	{#if replyTo}''')

edit(composer, '''	async function onSubmit() {
		const text = textContent.trim();
		if (text === "") return;
		try {
			await onSend([draftFromMessage({ type: "Text", body: { text } })]);
			textContent = "";
			drafts.discard(conversationId);''', '''	const readTranslation = useTranslation();
	let sendingText = $state(false);
	let composerAlive = true;
	onDestroy(() => { composerAlive = false; });

	async function onSubmit() {
		const original = textContent;
		const text = original.trim();
		if (disabled || sendingText || text === "") return;
		const chatId = conversationId;
		const replyId = replyTo?.messageId;
		const translator = readTranslation();
		sendingText = true;
		try {
			const outgoing = translator?.autoSend ? await translator.prepareOutgoing(text) : text;
			if (!outgoing || !composerAlive || disabled || chatId !== conversationId
				|| original !== textContent || replyId !== replyTo?.messageId
				|| translator !== readTranslation()) return;
			await onSend([draftFromMessage({ type: "Text", body: { text: outgoing } })]);
			if (composerAlive && chatId === conversationId && textContent === original) {
				textContent = "";
				drafts.discard(chatId);
			}''')
edit(composer, '''				label: t("chat.composer.errors.sendFailed"),
				error,
			});
		}
	}''', '''				label: t("chat.composer.errors.sendFailed"),
				error,
			});
		} finally {
			sendingText = false;
		}
	}''')
edit(composer, '<ComposerSubmitButton />', '<ComposerSubmitButton busy={sendingText} />')
submit = chat / "message-composer/ComposerSubmitButton.svelte"
edit(submit, 'const { disabled } = $derived(getMessageComposerContext()());', '''let { busy = false }: { busy?: boolean } = $props();
	const { disabled } = $derived(getMessageComposerContext()());''')
edit(submit, '\t{disabled}', '\tdisabled={disabled || busy}')

copy(native / "src/chat_translation.rs")
lib = native / "src/lib.rs"
edit(lib, "mod child_scroller;", '''mod child_scroller;
#[cfg(target_os = "ios")]
mod chat_translation;''')
edit(lib, 'media_picker::ios::pick_ios_media,', '''media_picker::ios::pick_ios_media,
            #[cfg(target_os = "ios")]
            chat_translation::translate_chat,''')

# XcodeGen already includes Sources. The checked-in Xcode project is also
# built directly by the sideload workflow, so add both file and build refs.
copy(apple / "Sources/open-grind/ChatTranslation.swift")
main = apple / "Sources/open-grind/main.mm"
edit(main, '#include "bindings/bindings.h"', '''#include "bindings/bindings.h"
#include <stdint.h>

extern "C" {
    typedef void (*TranslationReply)(uint64_t, const char *);
    void og_chat_translate(const char *, uint8_t, uint64_t, TranslationReply);
    void og_register_chat_translation(decltype(&og_chat_translate));
}''')
edit(main, 'ffi::start_app();', '''og_register_chat_translation(&og_chat_translate);
	ffi::start_app();''')
project = apple / "open-grind.xcodeproj/project.pbxproj"
for line in project.read_text(encoding="utf-8").splitlines():
    if "/* main.mm" in line:
        added = (line.replace("main.mm", "ChatTranslation.swift")
                 .replace("sourcecode.cpp.objcpp", "sourcecode.swift")
                 .replace("958AEB08DC253BDEBCDAD1DD", "CAAA19261216DDA139E023BC")
                 .replace("24921155B146EBBBD04774DF", "CAAA19261216DDA139E023BD"))
        edit(project, line, line + "\n" + added)
if changes[project].count("/* ChatTranslation.swift") != 5:
    raise ValueError("Unexpected number of Xcode file references")

for path, text in changes.items():
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
subprocess.run(["git", "-C", str(root), "add", "--", *[str(p.relative_to(root)) for p in changes]], check=True)
print("Applied chat translation.")
