from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(sys.argv[1]).resolve()
HERE = Path(__file__).resolve().parent


def edit(contents, before, after):
    if contents.count(after) == 1:
        return contents
    if contents.count(before) != 1:
        raise RuntimeError(f"Unexpected preference/scroll anchor: {before!r}")
    return contents.replace(before, after, 1)


changes = []
def patch(path, *edits):
    path = ROOT / path
    text = path.read_text(encoding="utf-8")
    for before, after in edits:
        text = edit(text, before, after)
    changes.append((path, text))

chat = "src/routes/(protected)/chat/[conversationId]/"
settings = "src/routes/(protected)/(navbar)/settings/(subpage)/app/privacy/"
patch("src/lib/app-data/preferences.svelte.ts", (
    "const preferencesSchema = z.object({",
    "const preferencesSchema = z.object({\n\tconfirmQuickBlock: z.boolean().default(false).catch(false),",
))
patch(settings + "+page.svelte", (
    'import PreferenceSwitchSetting from "../PreferenceSwitchSetting.svelte";',
    'import PreferenceSwitchSetting from "../PreferenceSwitchSetting.svelte";\n\timport QuickBlockSetting from "./QuickBlockSetting.svelte";',
), ("</script>", "</script>\n\n<QuickBlockSetting />"))
patch(chat + "conversation-state.svelte.ts", (
    "loadingMore = $state(false);", "loadingMore = $state(false);\n\thistoryRevision = $state(0);",
), (
    "commit(() => {\n\t\t\t\tthis.messages = removeDuplicateMessages([",
    "commit(() => {\n\t\t\t\tthis.historyRevision++;\n\t\t\t\tthis.messages = removeDuplicateMessages([",
))
patch(chat + "messages/ConversationMessages.svelte", (
    'let lastFirstId = "";', 'let lastFirstId = "";\n\tlet lastHistoryRevision = 0;',
), (
    'scrollDone = false;\n\t\t\tlastFirstId = "";',
    'scrollDone = false;\n\t\t\tlastFirstId = "";\n\t\t\tlastHistoryRevision = conversationState.historyRevision;',
), (
    "const firstMessage = conversationState.messages.at(0);",
    "const revision = conversationState.historyRevision;\n\t\tconst paged = revision !== lastHistoryRevision;\n\t\tlastHistoryRevision = revision;\n\t\tconst firstMessage = conversationState.messages.at(0);",
), (
    "scrollDone &&\n\t\t\tfirstMessage", "!paged &&\n\t\t\tscrollDone &&\n\t\t\tfirstMessage",
))
for path, contents in changes:
    path.write_text(contents, encoding="utf-8", newline="\n")
setting = ROOT / settings / "QuickBlockSetting.svelte"
shutil.copyfile(HERE / setting.name, setting)
if "--stage" in sys.argv:
    subprocess.run(["git", "-C", str(ROOT), "add", "--", *(str(p.relative_to(ROOT)) for p in [*(p for p, _ in changes), setting])], check=True)
print("Applied block preference and pagination stability.")
