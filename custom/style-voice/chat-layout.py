"""Apply three distinct conversation presentations to the pinned, already patched source.

All message data, state, access checks, handlers and native bridges stay in their
existing components.  Only presentation is changed.
"""
from pathlib import Path
import subprocess
import sys

root = Path(sys.argv[1]).resolve()
here = Path(__file__).resolve().parent
chat = root / "src/routes/(protected)/chat/[conversationId]"
changes = {}


def read(path):
    return changes.get(path, None) if path in changes else path.read_text(encoding="utf-8")


def edit(path, before, after):
    source = read(path)
    if source.count(before) != 1:
        raise ValueError(f"Unexpected chat layout anchor {path.name}: {before[:100]}")
    changes[path] = source.replace(before, after, 1)


def imports(path, additions):
    edit(path, '<script lang="ts">', '<script lang="ts">\n' + additions)


style_import = '\timport { activeStyle } from "#lib/app-data/custom-style.ts";'

nav = chat / "conversation-nav-bar/ConversationNavBar.svelte"
imports(nav, style_import + '''
	import CaretLeftIcon from "phosphor-svelte/lib/CaretLeftIcon";''')
# Keep the existing Original header; alternate headers use a different DOM.
source = read(nav)
start = source.index("<ProgressiveBlur")
end = source.rindex("</ProgressiveBlur>") + len("</ProgressiveBlur>")
original = source[start:end]
# The original header already includes the functional quick actions and translator.
# Reuse those same components with the same key boundaries in each layout.
actions_start = original.index("{#key conversationState}")
actions_end = original.index("{/key}", original.index("{/key}", actions_start) + len("{/key}")) + len("{/key}")
actions = original[actions_start:actions_end]
alternate = """
{:else}
	<nav data-og-chat-header={$activeStyle} aria-label={t("chat.conversation.navBar.a11y.navigation")}
		class="absolute z-10 w-full shrink-0" {@attach topChrome}>
		<div data-og-header-back>
			<BackLink href="/chat" label={t("chat.conversation.navBar.a11y.back")}
				class="flex min-h-11 min-w-11 items-center justify-center rounded-full">
				<CaretLeftIcon size={25} weight="bold" />
			</BackLink>
		</div>
		<div data-og-header-profile>
			{#if conversationState.profile !== null}
				<ConversationNavBarProfile profile={conversationState.profile} />
			{:else if conversationState.error}
				<span class="truncate text-sm">{t("chat.conversation.errors.loadFailed")}</span>
			{:else}
				<Skeleton class="size-9 rounded-full" />
			{/if}
		</div>
		<div data-og-header-tools>
			{#if conversationState.profile !== null}
				""" + actions + """
			{/if}
		</div>
	</nav>
{/if}"""
changes[nav] = source[:start] + "{#if $activeStyle === \"original\"}\n" + original + alternate + source[end:]

profile = chat / "conversation-nav-bar/ConversationNavBarProfile.svelte"
edit(profile, 'href="/profile/{profile.profileId}"', 'href="/profile/{profile.profileId}"\n\tdata-og-profile-link')
edit(profile, '<Card.Header class="flex items-center gap-4 px-0">', '<Card.Header class="flex items-center gap-4 px-0" data-og-profile-header>')
edit(profile, '<Avatar.Root class="size-avatar after:rounded-full">', '<Avatar.Root class="size-avatar after:rounded-full" data-og-profile-avatar>')
edit(profile, '<div class="flex min-w-0 flex-col">', '<div class="flex min-w-0 flex-col" data-og-profile-details>')

composer = chat / "message-composer/MessageComposer.svelte"
imports(composer, style_import)
source = read(composer)
start = source.index('<div class="relative h-full w-full rounded-composer bg-popover">')
end = source.index('\n\t{#key conversationId}\n\t\t<ComposerSendMedia', start)
original = source[start:end]
# The alternatives deliberately rearrange the functional elements; there are
# no simulated calls or placeholders and no new messaging code.
snippets = """
{#snippet attachments()}
	<ComposerAttachmentsTrigger
		bind:ref={attachmentsTrigger}
		onClick={() => sheets.setOpen({ conversationId, sheet: "attachments", open: true })}
	/>
{/snippet}
{#snippet stickers()}
	<ComposerStickersTrigger
		bind:ref={stickersTrigger}
		onClick={() => sheets.setOpen({ conversationId, sheet: "stickers", open: true })}
	/>
{/snippet}
{#snippet field()}
	<MessageTextInput placeholder={t("common.chat.writeMessage")} padding="px-3"
		{disabled} bind:value={textContent} bind:ref={textInput} onEscape={onCancelReply} />
{/snippet}
{#snippet sendOrRecord()}
	{#if textContent === ""}
		<ComposerVoiceMessage />
	{:else}
		<ComposerSubmitButton busy={sendingText} />
	{/if}
{/snippet}
"""
# These snippets belong outside the form so the original branch and form
# submit behavior remain unchanged.
source = source.replace("\n<form\n", "\n" + snippets + "\n<form\n", 1)
start = source.index(original)
end = start + len(original)
alternate = """
	{:else if $activeStyle === "classic-ios"}
		<div data-og-composer="classic-ios">
			<div data-og-composer-tool="attach">{@render attachments()}</div>
			<div data-og-composer-tool="sticker">{@render stickers()}</div>
			<div data-og-composer-field>
				{@render field()}
				<div data-og-composer-tool="send">{@render sendOrRecord()}</div>
			</div>
		</div>
	{:else}
		<div data-og-composer="social">
			<div data-og-composer-tool="attach">{@render attachments()}</div>
			<div data-og-composer-field>
				{@render field()}
				<div data-og-composer-tool="sticker">{@render stickers()}</div>
				<div data-og-composer-tool="send">{@render sendOrRecord()}</div>
			</div>
		</div>
	{/if}"""
changes[composer] = source[:start] + '{#if $activeStyle === "original"}\n\t' + original + alternate + source[end:]
edit(composer, 'data-slot="message-composer"', 'data-slot="message-composer"\n\tdata-og-composer-mode={$activeStyle}')

# Use a plus icon for attachment selection and a different send affordance,
# while retaining the existing click, focus and submit handlers.
attachment = chat / "message-composer/attachments/ComposerAttachmentsTrigger.svelte"
imports(attachment, style_import + '\n\timport PlusIcon from "phosphor-svelte/lib/PlusIcon";')
edit(attachment, '<PaperclipIcon {...props} class="size-5.5" />', '''{#if $activeStyle === "original"}
				<PaperclipIcon {...props} class="size-5.5" />
			{:else}
				<PlusIcon {...props} class="size-5.5" weight="bold" />
			{/if}''')
submit = chat / "message-composer/ComposerSubmitButton.svelte"
imports(submit, style_import + '\n\timport ArrowUpIcon from "phosphor-svelte/lib/ArrowUpIcon";')
edit(submit, '<PaperPlaneRightIcon weight="fill" {...props} />', '''{#if $activeStyle === "classic-ios"}
			<ArrowUpIcon {...props} weight="bold" />
		{:else}
			<PaperPlaneRightIcon weight="fill" {...props} />
		{/if}''')
recorder = chat / "message-composer/voice-message/VoiceRecorder.svelte"
edit(recorder, '<div class="absolute inset-x-0 bottom-0 z-30', '<div data-og-voice-overlay class="absolute inset-x-0 bottom-0 z-30')

messages = chat / "messages/MessagesList.svelte"
edit(messages, '<div class="flex flex-col gap-1 empty:hidden" {@attach roving.container}>',
     '<div data-og-message-list class="flex flex-col gap-1 empty:hidden" {@attach roving.container}>')
edit(messages, '{message}\n\t\t\trovingItem=', '{message}\n\t\t\tpeerMediaHash={conversationState.profile?.mediaHash ?? null}\n\t\t\trovingItem=')
message = chat / "messages/message/Message.svelte"
edit(message, '\t\tmessage,\n\t\trovingItem,', '\t\tmessage,\n\t\tpeerMediaHash = null,\n\t\trovingItem,')
edit(message, 'message: ApiResponseMessage;\n\t\trovingItem?', 'message: ApiResponseMessage;\n\t\tpeerMediaHash?: string | null;\n\t\trovingItem?')
edit(message, '<MessageWrapper\n\t\tid=', '<MessageWrapper\n\t\t{peerMediaHash}\n\t\tid=')
edit(message, '<div class={["relative z-1 flex flex-col gap-0.5", { "mt-3": firstInStack }]}>',
     '<div data-og-message-row data-og-side={isOut ? "out" : "in"} data-og-first={firstInStack} class={["relative z-1 flex flex-col gap-0.5", { "mt-3": firstInStack }]}>')
edit(message, 'id={statusId}\n\t\t\tclass=', 'id={statusId}\n\t\t\tdata-og-message-status\n\t\t\tclass=')

frame = chat / "messages/message/MessageWrapper.svelte"
imports(frame, style_import + '\n\timport UserAvatar from "#lib/components/profile/UserAvatar.svelte";')
edit(frame, '\t\tid,\n\t\tclone', '\t\tid,\n\t\tpeerMediaHash = null,\n\t\tclone')
edit(frame, 'id?: string;\n\t\tclone?', 'id?: string;\n\t\tpeerMediaHash?: string | null;\n\t\tclone?')
edit(frame, 'const { isOut } = $derived(getMessageContext()());', 'const { isOut, lastInStack } = $derived(getMessageContext()());')
edit(frame, '\t{id}\n\t{@attach attachFrame}', '\t{id}\n\tdata-og-frame\n\tdata-og-clone={clone}\n\tdata-og-side={isOut ? "out" : "in"}\n\t{@attach attachFrame}')
edit(frame, '\t{#if quoted}', '''	{#if $activeStyle === "social" && !clone && !isOut && lastInStack}
		<div data-og-peer-avatar aria-hidden="true">
			<UserAvatar mediaHash={peerMediaHash} class="size-full *:rounded-full" />
		</div>
	{/if}
	{#if quoted}''')
bubble = chat / "messages/message/MessageBubble.svelte"
edit(bubble, 'const { lastInStack, isOut } =', 'const { firstInStack, lastInStack, isOut } =')
edit(bubble, 'data-slot="message-bubble"', '''data-slot="message-bubble"
	data-og-side={isOut ? "out" : "in"}
	data-og-first={firstInStack}
	data-og-last={lastInStack}''')
tail = chat / "messages/message/MessageTail.svelte"
edit(tail, '<svg\n\tviewBox=', '<svg\n\tdata-og-bubble-tail\n\tviewBox=')
date = chat / "messages/message/MessageDateGroup.svelte"
edit(date, '<span class="mb-4 text-center text-xs text-muted-foreground">', '<span data-og-date class="mb-4 text-center text-xs text-muted-foreground">')

for path, source in changes.items():
    path.write_text(source, encoding="utf-8", newline="\n")
subprocess.run(["git", "-C", str(root), "add", "--", *[str(p.relative_to(root)) for p in changes]], check=True)
print("Applied independently structured Classic iOS and Social chat layouts.")
