from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(sys.argv[1]).resolve()
HERE = Path(__file__).resolve().parent
DEST = ROOT / "src/routes/(protected)/chat/[conversationId]/conversation-nav-bar"


def edit(text, before, after):
    if text.count(before) == 1 and after not in text:
        return text.replace(before, after, 1)
    if text.count(after) == 1:
        return text
    raise RuntimeError(f"Unexpected chat header layout: {before!r}")


nav = DEST / "ConversationNavBar.svelte"
profile = DEST / "ConversationNavBarProfile.svelte"
nav_text = edit(
    nav.read_text(encoding="utf-8"),
    'import LocalAttachments from "./LocalAttachments.svelte";',
    'import ChatQuickActions from "./ChatQuickActions.svelte";',
)
nav_text = edit(
    nav_text,
    '{#key conversationState.conversationId}<LocalAttachments chat={conversationState.conversationId} />{/key}',
    """{#key conversationState}
			{#key conversationState.profile.profileId}
				<ChatQuickActions state={conversationState} peerId={conversationState.profile.profileId} />
			{/key}
		{/key}""",
)
profile_text = edit(
    profile.read_text(encoding="utf-8"),
    'class="flex-1 rounded-s-[--spacing(9.5)]',
    'class="min-w-0 flex-1 rounded-s-[--spacing(9.5)]',
)
for path, contents in [(nav, nav_text), (profile, profile_text)]:
    path.write_text(contents, encoding="utf-8", newline="\n")
copies = [DEST / filename for filename in ["ChatQuickActions.svelte", "chat-attachments.ts", "chat-attachments.test.ts", "ChatQuickActions.svelte.test.ts"]]
for target in copies:
    shutil.copyfile(HERE / target.name, target)
e2e = ROOT / "e2e" / "chat-quick-actions.spec.ts"
shutil.copyfile(HERE / e2e.name, e2e)
copies.append(e2e)
if "--stage" in sys.argv:
    subprocess.run(
        ["git", "-C", str(ROOT), "add", "--", *(str(p.relative_to(ROOT)) for p in [nav, profile, *copies])],
        check=True,
    )
print("Applied chat header block and direct photo gallery.")

subprocess.run([sys.executable, str(HERE / "apply_preferences_paging.py"), str(ROOT), *sys.argv[2:]], check=True)
