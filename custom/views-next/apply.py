"""Apply the Views-only follow-up after custom/apply.py's original history patch."""
import argparse
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
parser.add_argument("root", type=Path)
parser.add_argument("--stage", action="store_true")
args = parser.parse_args()
root = args.root.resolve()
views = root / "src/routes/(protected)/(navbar)/interest/views"
changes = {}


def edit(name, *replacements):
    path = views / name
    text = path.read_text(encoding="utf-8")
    for old, new in replacements:
        if new and new in text:
            continue
        if not new and old not in text:
            continue
        if text.count(old) != 1:
            raise ValueError(f"Unexpected {name} source: {old!r}")
        text = text.replace(old, new)
    changes[path] = text


edit("views-state.svelte.ts",
     ('import { accountScoped } from "#lib/api/account-caches.ts";',
      '''import { accountScoped } from "#lib/api/account-caches.ts";
import { signedInProfileIdSnapshot } from "#lib/api/current-session.ts";
import { rememberVisibleVisitors } from "./opened-visitor-history.ts";'''),
     ('constructor() {', 'constructor(owner = signedInProfileIdSnapshot()) {'),
     ('\t\tthis.start();', '\t\tthis.#owner = owner;\n\t\tthis.start();'),
     ('\tenablingViewedMe = $state(false);', '''\tenablingViewedMe = $state(false);
	#owner: number | null;
	#historyGeneration = 0;
	historyProfiles = $state.raw<ViewerProfile[]>([]);
	historyUnavailable = $state(false);

	#recordVisible(profiles: ViewerProfile[]) {
		const generation = ++this.#historyGeneration;
		const current = () => this.#historyGeneration === generation;
		this.historyProfiles = [];
		void rememberVisibleVisitors(profiles, this.#owner, current).then((confirmed) => {
			if (!current()) return;
			this.historyUnavailable = confirmed === null;
			this.historyProfiles = confirmed?.filter(p => isProfileViewable(p.profileId)) ?? [];
		});
	}'''),
     ('\t\t\tthis.#profiles = this.#profiles.filter(',
      '''\t\t\tthis.historyProfiles = this.historyProfiles.filter(p => p.profileId !== profileId);
			this.#profiles = this.#profiles.filter('''),
     ('\t\tthis.#viewedMeHidden = snapshot.viewedMeHidden;',
      '''\t\tthis.#viewedMeHidden = snapshot.viewedMeHidden;
		this.#recordVisible(snapshot.viewedMeHidden ? [] : snapshot.profiles);'''),
     ('\t\tthis.#unsubscribeProfileEdits();', '\t\tthis.#historyGeneration++;\n\t\tthis.#unsubscribeProfileEdits();'),
     ('accountScoped(() => new ViewsState())', 'accountScoped((owner) => new ViewsState(owner))'))
edit("ViewedProfile.svelte",
     ('\timport { isPlainClick } from "#lib/util/plain-click.ts";\n', ''),
     ('\timport { rememberOpenedVisitor } from "./opened-visitor-history.ts";\n', ''),
     ('\t\tonclick={(event) => { if (isPlainClick(event)) rememberOpenedVisitor(view.profileId); }}\n', ''))
edit("ViewsGrid.svelte",
     ('\tconst currentProfiles = $derived(views.views.flatMap(entry => entry.type === "profile" ? [entry.profile] : []));\n', ''),
     ('<OpenedVisitorHistory current={currentProfiles} />',
      '<OpenedVisitorHistory current={views.historyProfiles} unavailable={views.historyUnavailable} />'))
edit("OpenedVisitorHistory.svelte",
     ('let { current }: {current:ViewerProfile[]} = $props();',
      '''let { current, unavailable }: {current:ViewerProfile[]; unavailable:boolean} = $props();
 function confirmed(id:number) { return current.some(p=>p.profileId===id) && isProfileViewable(id); }'''),
     ('let entries=$state(openedVisitorHistory());',
      '''let entries=$state(openedVisitorHistory());
 $effect(()=>{ void current; entries=openedVisitorHistory(); });'''),
     ('if(busy!==null)return;', 'if(busy!==null||!confirmed(id)||!isAccountEpochCurrent(epoch))return;'),
     ('if(!isProfileViewable(id)||blocks.some', 'if(!confirmed(id)||blocks.some'),
     ('if(profile.profileId!==id||!isProfileViewable(id))',
      'if(profile.profileId!==id||!confirmed(id))'),
     ('Profiles you selected in Views · up to 100, last 30 days.',
      'Visible visitors are saved automatically on this device · up to 100, last 30 days.'),
     ('{#if notice}<p role="status"', '''{#if unavailable}<p role="status" class="text-sm">Could not verify or save visitors. Refresh Views to retry.</p>{/if}
 {#if notice}<p role="status"'''),
     ('>Saved profile</div>', '>Not in the current visible list</div>'),
     ('disabled={busy!==null} onclick={()=>void openProfile(entry.profileId)}>{busy===entry.profileId?"Checking…":"Open profile"}</button>',
      'disabled={!view||busy!==null} onclick={()=>void openProfile(entry.profileId)}>{busy===entry.profileId?"Checking…":"Open profile"}</button>'),
     ('Open a visible visitor profile in Recent to add it here.',
      'Visible visitors will appear here automatically when Views updates.'))

# One history page with a shortcut on the main grid. Reuse the same
# account-scoped list so a visible visit is recorded without a profile click.
grid = views / "ViewsGrid.svelte"
code = changes[grid]
start = code.index('<div class="flex gap-1 rounded-lg bg-secondary p-1" aria-label="Views mode">')
end = code.index('{:else if views.loading}', start)
code = code[:start] + '''<a class="flex min-h-11 items-center justify-between rounded-xl bg-secondary px-4 text-sm font-medium" href="/visitor-history">Visitor history <span aria-hidden="true">›</span></a>
			{#if views.loading}''' + code[end + len('{:else if views.loading}'):]
changes[grid] = code.replace('\timport OpenedVisitorHistory from "./OpenedVisitorHistory.svelte";\n', '').replace('\tlet historyShowing = $state(false);\n', '')
page = root / 'src/routes/(protected)/visitor-history/+page.svelte'
page.parent.mkdir(parents=True, exist_ok=True)
changes[page] = (HERE / 'history-page.svelte').read_text(encoding='utf-8')

for filename in ["opened-visitor-history.ts", "visitor-history.test.ts"]:
    changes[views / filename] = (HERE / filename).read_text(encoding="utf-8")

for path, text in changes.items():
    if not path.exists() or path.read_text(encoding="utf-8") != text:
        path.write_text(text, encoding="utf-8")

if args.stage:
    subprocess.run(["git", "add", "--", *(str(p.relative_to(root)) for p in changes)], cwd=root, check=True)
print("Applied automatic history for visible visitors.")
