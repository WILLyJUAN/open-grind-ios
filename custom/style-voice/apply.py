"""Add optional visual themes and voice support without modifying existing navigation or album features."""
from pathlib import Path
import subprocess
import sys

root = Path(sys.argv[1]).resolve()
here = Path(__file__).resolve().parent
chat = root / "src/routes/(protected)/chat/[conversationId]"
native = root / "src-tauri"
apple = native / "gen/apple"
changes = {}

def read(path):
    return changes[path] if path in changes else path.read_text(encoding="utf-8")

def edit(path, before, after):
    text = read(path)
    if text.count(before) != 1 or after in text:
        raise ValueError(f"Unexpected style/voice patch target {path}: {before}")
    changes[path] = text.replace(before, after, 1)

def copy(source, destination):
    if destination.exists():
        raise ValueError(f"Unexpected existing file: {destination}")
    changes[destination] = (here / source).read_text(encoding="utf-8")

copy("style.ts", root / "src/lib/app-data/custom-style.ts")
display = root / "src/routes/(protected)/(navbar)/settings/(subpage)/app/display"
copy("StyleSetting.svelte", display / "StyleSetting.svelte")
edit(display / "+page.svelte", '<script lang="ts">', '<script lang="ts">\n\timport StyleSetting from "./StyleSetting.svelte";')
edit(display / "+page.svelte", "<UnitsSetting />", "<StyleSetting />\n<UnitsSetting />")
layout = root / "src/routes/+layout.svelte"
edit(layout, 'import "../layout.css";', 'import "../layout.css";\n\timport { applyStyle, storedStyle, removeRetiredPreferences, startPowerPolicy } from "#lib/app-data/custom-style.ts";')
edit(layout, "onMount(() => {", "onMount(startPowerPolicy);\n\tonMount(() => {\n\t\tapplyStyle(storedStyle());\n\t\ttry { removeRetiredPreferences(localStorage); } catch { /* storage unavailable */ }")
css = root / "src/layout.css"
changes[css] = read(css).rstrip() + "\n\n" + (here / "themes.css").read_text(encoding="utf-8")

copy("voice-tools.ts", chat / "voice/voice-tools.ts")
copy("style-voice.test.ts", chat / "voice/style-voice.test.ts")
voice = chat / "message-composer/voice-message"
copy("VoiceRecorder.svelte", voice / "VoiceRecorder.svelte")
# Retain the existing composer placement and do not change the other send controls.
changes[voice / "ComposerVoiceMessage.svelte"] = '''<script lang="ts">
	import VoiceRecorder from "./VoiceRecorder.svelte";
	import ComposerVoiceMessageTrigger from "./ComposerVoiceMessageTrigger.svelte";
	import { currentPlatform } from "#lib/platform/os.ts";
</script>

{#if !__DEMO__ && currentPlatform() === "ios"}
	<VoiceRecorder />
{:else}
	<ComposerVoiceMessageTrigger />
{/if}
'''
copy("AudioMessage.svelte", chat / "messages/message/AudioMessage.svelte")
message = chat / "messages/message/Message.svelte"
edit(message, 'import AlbumContentMessage from "./AlbumContentMessage.svelte";', 'import AlbumContentMessage from "./AlbumContentMessage.svelte";\n\timport AudioMessage from "./AudioMessage.svelte";')
edit(message, '{:else if message.type === "Video" || message.type === "PrivateVideo"}', '''{:else if message.type === "Audio"}
			<AudioMessage message={message.body} conversationId={message.conversationId}
				messageId={message.messageId} delivered={status !== "pending" && status !== "error"} />
		{:else if message.type === "Video" || message.type === "PrivateVideo"}''')

copy("voice_tools.rs", native / "src/upload/voice_tools.rs")
edit(native / "src/upload/mod.rs", "pub(crate) mod bytes;", '''pub(crate) mod bytes;
#[cfg(target_os = "ios")]
pub(crate) mod voice_tools;''')
lib = native / "src/lib.rs"
edit(lib, "chat_translation::translate_chat,", '''chat_translation::translate_chat,
            #[cfg(target_os = "ios")]
            upload::voice_tools::voice_tool,
            #[cfg(target_os = "ios")]
            upload::voice_tools::upload_voice_message,''')
copy("VoiceTools.swift", apple / "Sources/open-grind/VoiceTools.swift")
main = apple / "Sources/open-grind/main.mm"
edit(main, "void og_register_chat_translation(decltype(&og_chat_translate));", '''void og_register_chat_translation(decltype(&og_chat_translate));
    void og_voice_tools(const char *, uint64_t, TranslationReply);
    void og_register_voice_tools(decltype(&og_voice_tools));''')
edit(main, "og_register_chat_translation(&og_chat_translate);", "og_register_chat_translation(&og_chat_translate);\n\tog_register_voice_tools(&og_voice_tools);")
project = apple / "open-grind.xcodeproj/project.pbxproj"
for line in read(project).splitlines():
    if "/* ChatTranslation.swift" in line:
        added = (line.replace("ChatTranslation.swift", "VoiceTools.swift")
                 .replace("CAAA19261216DDA139E023BC", "CAAA19261216DDA139E024BC")
                 .replace("CAAA19261216DDA139E023BD", "CAAA19261216DDA139E024BD"))
        edit(project, line, line + "\n" + added)
if read(project).count("/* VoiceTools.swift") != 5:
    raise ValueError("Unexpected number of native voice source references")

plist = apple / "open-grind_iOS/Info.plist"
edit(plist, "<key>NSLocationWhenInUseUsageDescription</key>", '''<key>NSMicrophoneUsageDescription</key>
	<string>Open Grind uses the microphone only when you choose to record a voice message.</string>
	<key>NSSpeechRecognitionUsageDescription</key>
	<string>Open Grind recognizes the audio of a voice message when you choose to transcribe it.</string>
	<key>NSLocationWhenInUseUsageDescription</key>''')
# XcodeGen can regenerate Info.plist; include the same purpose strings there.
yml = apple / "project.yml"
edit(yml, 'CFBundleVersion: "12000"', '''CFBundleVersion: "12000"
        NSMicrophoneUsageDescription: Open Grind uses the microphone only when you choose to record a voice message.
        NSSpeechRecognitionUsageDescription: Open Grind recognizes the audio of a voice message when you choose to transcribe it.''')

for path, text in changes.items():
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
subprocess.run(["git", "-C", str(root), "add", "--", *[str(path.relative_to(root)) for path in changes]], check=True)
print("Applied optional themes and iOS voice recording / transcription.")

# Keep the UI redesign separate from the voice bridge and all message operations.
subprocess.run([sys.executable, str(here / "chat-layout.py"), str(root)], check=True)
subprocess.run([sys.executable, str(here / "performance-ui-v3.py"), str(root)], check=True)
