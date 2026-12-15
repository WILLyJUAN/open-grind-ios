<script lang="ts">
	import { onDestroy, untrack } from "svelte";
	import { SvelteMap, SvelteSet } from "svelte/reactivity";
	import HeartIcon from "phosphor-svelte/lib/HeartIcon";
	import XIcon from "phosphor-svelte/lib/XIcon";
	import SlidersHorizontalIcon from "phosphor-svelte/lib/SlidersHorizontalIcon";
	import NavigationArrowIcon from "phosphor-svelte/lib/NavigationArrowIcon";
	import ChatCircleDotsIcon from "phosphor-svelte/lib/ChatCircleDotsIcon";
	import ProfileStatusIndicator from "#lib/components/profile/ProfileStatusIndicator.svelte";
	import { accountEpoch, isAccountEpochCurrent } from "#lib/api/account-caches.ts";
	import { signedInProfileIdSnapshot } from "#lib/api/current-session.ts";
	import { blockUser } from "#lib/api/browse/blocks.ts";
	import { sendMessage } from "#lib/api/messaging/messages.ts";
	import { isProfileViewable } from "#lib/api/users/profile-viewability.ts";
	import { getProfile, isUnviewableProfileError } from "#lib/api/users/profiles.ts";
	import { conversationIdFor } from "#lib/chat/conversation-id.ts";
	import { getOrCreateConversationsState } from "#lib/chat/conversations-context.svelte.ts";
	import { matureContentCovered } from "#lib/components/mature-content/mature-content.ts";
	import DistanceFormatted from "#lib/components/profile/DistanceFormatted.svelte";
	import { gridState } from "#lib/grid/grid-state.svelte.ts";
	import { knownDistance } from "#lib/grid/nearby.ts";
	import { getLocale } from "#lib/i18n/index.ts";
	import type { Profile } from "#lib/model/users/profiles.ts";
	import { profileMediaUrl } from "#lib/util/media.ts";
	import { recordProfileVisit } from "../profile/[profileId]/record-visit";
	import { candidates, direction, neighbourMeans, swipeHistory, swipeLabels, type Choice } from "./swipe-deck.ts";

	const me = signedInProfileIdSnapshot();
	const epoch = accountEpoch();
	const history = swipeHistory(me ?? 0);
	const inbox = me === null ? null : getOrCreateConversationsState(me);
	const labels = $derived(swipeLabels(getLocale()));
	const covered = $derived(matureContentCovered());
	const excluded = new SvelteSet(history.seen);
	const details = new SvelteMap<number, Profile>();
	const failures = new SvelteSet<number>();
	const resolving = new Set<number>();
	const unavailablePhotos = new SvelteSet<string>();
	const attemptedLazy = new SvelteSet<number>();
	let greeting = $state(history.greeting);
	let hide = $state(history.hideChats);
	let draft = $state("");
	let draftHide = $state(false);
	let settings = $state(false);
	let storageError = $state(history.unavailable);
	let feedback = $state("");
	let busy = $state<Choice | null>(null);
	let photo = $state(0);
	let loaded = $state("");
	let pinned = $state<number | null>(null);
	let moved = $state(0);
	let pointer = $state<{ id: number; start: number; top: number; width: number; target: number } | null>(null);
	let destroyed = false;
	let feedbackTimeout: ReturnType<typeof setTimeout> | undefined;
	const current = () => me !== null && !destroyed && isAccountEpochCurrent(epoch) && signedInProfileIdSnapshot() === me;
	const visible = () => current() && !document.hidden && !covered && !settings;
	onDestroy(() => { destroyed = true; clearTimeout(feedbackTimeout); });

	const chats = $derived.by(() => {
		if (!hide) return null;
		const ids = new Set<number>();
		for (const chat of inbox?.entries ?? []) {
			for (const person of chat.data.participants) ids.add(person.profileId);
		}
		return ids;
	});
	const photos = (p: Profile) => p.medias.map(m => m.mediaHash).filter(hash => hash.trim() && !unavailablePhotos.has(hash));
	const queue = $derived.by(() => {
		if (me === null || covered) return [];
		return candidates(gridState.profiles, me, excluded, chats).filter(row => {
			if (!isProfileViewable(row.id)) return false;
			const p = details.get(row.id);
			return !p || (photos(p).length > 0 && !(hide && (p.lastChatTimestamp ?? 0) > 0));
		});
	});
	const top = $derived(queue.find(p => p.id === pinned) ?? queue[0]);
	const profile = $derived(top && details.get(top.id));
	const images = $derived(profile ? photos(profile) : []);
	const index = $derived(photo < images.length ? photo : 0);
	const hash = $derived(images[index]);
	const distance = $derived(top ? knownDistance(top) : null);
	const means = $derived(neighbourMeans(gridState.profiles));
	const estimate = $derived(top ? means.get(top.id) : undefined);
	const ready = $derived(!!profile && !!hash && loaded === profile.profileId + "/" + hash);
	const busyLoading = $derived(gridState.loading || gridState.paging.running || gridState.refreshing);
	const lazy = $derived(gridState.profiles.filter(p => p.type === "lazy" && p.id !== me &&
		!attemptedLazy.has(p.id) && !excluded.has(p.id)));
	const more = $derived(!!gridState.nextPage);
	const failed = $derived(!!gridState.error || !!gridState.paging.failure);
	let filling = $state(false);
	let lastPage = $state<number | null>(null);
	const offReset = gridState.onStartOver(() => {
		attemptedLazy.clear();
		lastPage = null;
		cancelDrag();
	});
	onDestroy(offReset);

	function announce(message: string) {
		clearTimeout(feedbackTimeout);
		feedback = message;
		feedbackTimeout = setTimeout(() => { feedback = ""; }, 3800);
	}

	async function fetchCard(id: number) {
		if (!current() || resolving.has(id) || details.has(id) || failures.has(id)) return;
		resolving.add(id);
		try {
			const result = await getProfile(id);
			if (!current() || !isProfileViewable(id)) return;
			if (result.profileId !== id) { failures.add(id); return; }
			details.set(id, result);
		} catch (error) {
			if (!current()) return;
			if (isUnviewableProfileError(error)) excluded.add(id);
			else failures.add(id);
		} finally { resolving.delete(id); }
	}

	// Only fetch a small look-ahead window, never record a visit for preloads.
	$effect(() => {
		if (settings || covered) return;
		for (const row of queue.slice(0, 3)) {
			if (!details.has(row.id) && !failures.has(row.id)) untrack(() => void fetchCard(row.id));
		}
	});
	$effect(() => {
		if (me === null || covered || settings || filling || busyLoading || failed || busy) return;
		const batch = lazy.slice(0, 3);
		const needsMore = queue.length < 4;
		if (batch.length && (needsMore || attemptedLazy.size < 3)) {
			filling = true;
			for (const p of batch) attemptedLazy.add(p.id);
			untrack(() => void Promise.all(batch.map(p => gridState.resolveProfile(p.id)))
				.finally(() => { filling = false; }));
		} else if (queue.length < 4 && more && gridState.nextPage !== lastPage) {
			lastPage = gridState.nextPage;
			untrack(() => void gridState.paging.run());
		}
	});

	$effect(() => {
		const id = top?.id;
		untrack(() => {
			if (pinned !== id) {
				cancelDrag();
				pinned = id ?? null;
				photo = 0;
				loaded = "";
			}
		});
	});

	function remember(id?: number) {
		if (current()) storageError = !history.save(greeting, hide, id);
	}
	function viewed(id: number, key: string) {
		if (me === null || !visible() || top?.id !== id || hash !== key) return;
		loaded = id + "/" + key;
		if (!history.seen.has(id)) {
			remember(id);
			void recordProfileVisit({ profileId: id, ourProfileId: me });
		}
	}
	function retry() {
		failures.clear();
		unavailablePhotos.clear();
		attemptedLazy.clear();
		lastPage = null;
		if (gridState.paging.failure) gridState.paging.retry();
		else if (!top || gridState.error) gridState.retry();
	}
	function changePhoto(delta: number) {
		if (!busy && images.length > 1) photo = (index + delta + images.length) % images.length;
	}

	async function decide(action: Choice, id: number) {
		if (me === null || busy || !ready || !visible() || top?.id !== id || id === me ||
			!isProfileViewable(id) || !greeting.trim()) return;
		busy = action;
		const conversationId = conversationIdFor({ profileId: id, ourProfileId: me });
		try {
			if (action === "block") {
				await blockUser({ profileId: id });
				if (isAccountEpochCurrent(epoch) && isProfileViewable(id)) throw new Error("Block unconfirmed");
			} else {
				await sendMessage({ toUserId: id, message: { type: "Text", body: { text: greeting } } });
			}
		} catch {
			if (current()) announce(action === "block" ? labels.blockError : labels.sendError);
			return;
		} finally {
			busy = null;
			moved = 0;
		}
		if (!isAccountEpochCurrent(epoch)) return;
		if (current()) {
			excluded.add(id);
			details.delete(id);
			announce(action === "block" ? labels.blocked : labels.sent);
		}
		if (action === "block") inbox?.remove(conversationId);
		else {
			inbox?.invalidateConversation(conversationId);
			void inbox?.ensureLoaded(conversationId);
		}
	}

	function cancelDrag() { pointer = null; moved = 0; }
	function start(event: PointerEvent & { currentTarget: HTMLButtonElement }) {
		if (!event.isPrimary || event.button !== 0 || !top || busy || !ready || !visible() || pointer) return;
		event.currentTarget.setPointerCapture(event.pointerId);
		pointer = { id: event.pointerId, start: event.clientX, top: event.clientY,
			width: event.currentTarget.clientWidth, target: top.id };
	}
	function move(event: PointerEvent) {
		if (pointer?.id !== event.pointerId) return;
		const dx = event.clientX - pointer.start;
		const dy = event.clientY - pointer.top;
		if (Math.abs(dy) > 16 && Math.abs(dy) > Math.abs(dx)) { cancelDrag(); return; }
		moved = dx;
	}
	function release(event: PointerEvent & { currentTarget: HTMLButtonElement }) {
		const drag = pointer;
		if (!drag || drag.id !== event.pointerId) return;
		const dx = event.clientX - drag.start, dy = event.clientY - drag.top;
		const action = direction(dx, dy, drag.width);
		cancelDrag();
		if (top?.id !== drag.target || !visible()) return;
		if (action) void decide(action, drag.target);
		else if (Math.hypot(dx, dy) < 9) changePhoto(drag.start - event.currentTarget.getBoundingClientRect().left < drag.width * 0.28 ? -1 : 1);
	}
</script>

<section class="swipes pt-header-clear-21 pb-nav-clear" aria-label={labels.swipes}>
	<div class="deck">
	{#if settings}
		<form onsubmit={(event) => {
			event.preventDefault();
			if (!draft.trim()) return;
			greeting = draft.trim();
			hide = draftHide;
			remember();
			settings = false;
		}}>
			<h2>{labels.settings}</h2>
			<label>{labels.greeting}
				<textarea maxlength="500" required rows="3" bind:value={draft}></textarea>
			</label>
			<label class="option"><input type="checkbox" bind:checked={draftHide} />{labels.hide}</label>
			<div class="pair">
				<button type="button" onclick={() => settings = false}>{labels.cancel}</button>
				<button class="apply" type="submit" disabled={!draft.trim()}>{labels.apply}</button>
			</div>
		</form>
	{:else}
		<div class="stage">
			{#if covered || me === null}
				<div class="empty">{labels.covered}</div>
			{:else if top && failures.has(top.id)}
				<div class="empty">
					{labels.failed}
					<button type="button" onclick={retry}>{labels.retry}</button>
					<button type="button" onclick={() => { if (top) excluded.add(top.id); }}>{labels.skip}</button>
				</div>
			{:else if top && profile && hash}
				{@const id = top.id}
				{@const key = hash}
				{@const name = profile.displayName?.trim() || top.displayName || labels.profile}
				{@const age = profile.age ?? top.age}
				{#key id}
					<article class:dragging={!!pointer} class="card"
						style:transform={"translateX(" + moved + "px) rotate(" + moved/22 + "deg)"}>
						<button type="button" class="picture" aria-label={labels.next}
							onpointerdown={start} onpointermove={move} onpointerup={release}
							onpointercancel={cancelDrag} onlostpointercapture={cancelDrag}
							onclick={(e) => { if (e.detail === 0) changePhoto(1); }}>
							{#key key}
								<img src={profileMediaUrl({ mediaHash: key, size: "full" })}
									alt={name} draggable="false" onload={() => viewed(id,key)}
									onerror={() => { if (current() && id === top?.id) unavailablePhotos.add(key); }} />
							{/key}
						</button>
						<div class="shade"></div>
						{#if images.length > 1}
							<div class="ticks" aria-hidden="true">
								{#each images as _, n}<span class:active={n === index}></span>{/each}
							</div>
						{/if}
						<div class="distance" title={distance === null && estimate !== undefined ? labels.estimate : undefined}>
							<NavigationArrowIcon size={14} weight="fill" />
							{#if distance !== null}
								<DistanceFormatted {distance} />
							{:else if estimate !== undefined}
								<span>≈<DistanceFormatted distance={estimate} /></span>
							{:else}{labels.unknown}{/if}
						</div>
						{#if images.length > 1}
							<div class="counter">{index + 1} / {images.length}</div>
							<button class="sr-only" type="button" onclick={() => changePhoto(-1)}>{labels.previous}</button>
						{/if}
						{#if busy || Math.abs(moved) > 20}
							{@const left = busy ? busy === "block" : moved < 0}
							<div class="stamp" class:left>{left ? labels.block : labels.send}{busy ? "…" : ""}</div>
						{/if}
						<div class="identity">
							<div class="heading">
								<h2 dir="auto">{name}</h2>
								{#if age}<span class="age">{age}</span>{/if}
								<ProfileStatusIndicator onlineUntil={top.onlineUntil} isVisiting={top.isVisiting} />
							</div>
							{#if profile.aboutMe?.trim()}<p dir="auto">{profile.aboutMe}</p>{/if}
						</div>
					</article>
				{/key}
				{#each queue.slice(1,3) as row (row.id)}
					{@const next = details.get(row.id)?.medias[0]?.mediaHash}
					{#if next}<img hidden alt="" src={profileMediaUrl({ mediaHash: next, size: "full" })} />{/if}
				{/each}
			{:else if failed || (!busyLoading && !filling && !lazy.length && !top)}
				<div class="empty">
					{failed ? labels.failed : labels.empty}
					<button type="button" onclick={retry}>{failed ? labels.retry : labels.refresh}</button>
				</div>
			{:else}
				<div class="empty" role="status">{labels.loading}</div>
			{/if}
		</div>
		<div role="status" class="status" class:warning={!!feedback || storageError}>
			{#if feedback || storageError}{feedback || labels.storage}
			{:else}<ChatCircleDotsIcon size={17} weight="fill" /><span dir="auto">{greeting}</span>{/if}
		</div>
		<div class="actions">
			<button type="button" class="block" disabled={!ready || !!busy} onclick={() => top && decide("block", top.id)}>
				<XIcon size={25} weight="bold" />{labels.block}
			</button>
			<button type="button" class="settings" aria-label={labels.settings} disabled={!!busy}
				onclick={() => { cancelDrag(); draft = greeting; draftHide = hide; settings = true; }}>
				<SlidersHorizontalIcon size={22} />
			</button>
			<button type="button" class="send" disabled={!ready || !!busy} onclick={() => top && decide("send", top.id)}>
				<HeartIcon size={24} weight="fill" />{labels.send}
			</button>
		</div>
	{/if}
	</div>
</section>

<style>
	.swipes { position:absolute; inset:0; overflow:hidden; padding-inline:12px; color:#faf9ff; background:radial-gradient(ellipse at 88% 78%,#18302e70,transparent 52%),radial-gradient(ellipse at 0 84%,#501c3470,transparent 54%),#0d0d13; }
	.deck { max-width:520px; height:100%; margin:auto; display:flex; flex-direction:column; gap:8px; padding-block:7px 10px; }
	.stage { position:relative; flex:1; min-height:0; isolation:isolate; }
	.card,.picture,.shade,.empty { position:absolute; inset:0; width:100%; height:100%; border-radius:24px; overflow:hidden; }
	.card { color:white; background:#202126; box-shadow:0 10px 27px #0005; transition:transform .22s ease-out; transform-origin:bottom; animation:arrive .24s ease-out; }
	.card::after { content:""; position:absolute; inset:0; border-radius:inherit; border:1px solid #ffffff2b; pointer-events:none; }
	.card.dragging { transition:none; }
	.picture { touch-action:pan-y; user-select:none; -webkit-touch-callout:none; cursor:pointer; }
	.picture img { height:100%; width:100%; object-fit:cover; pointer-events:none; }
	.shade { pointer-events:none; background:linear-gradient(180deg,#0608116b,transparent 23%,transparent 45%,#08081355 65%,#080912f5); }
	.ticks { display:flex; gap:4px; position:absolute; inset:12px 16px auto; pointer-events:none; }
	.ticks span { height:3px; flex:1; border-radius:2px; background:#ffffff65; }
	.ticks .active { background:#ffda77; }
	.counter,.distance { position:absolute; top:24px; display:flex; align-items:center; gap:6px; padding:5px 11px; border-radius:20px; color:white; font-size:13px; font-weight:600; background:#0c0d18a6; backdrop-filter:blur(16px); box-shadow:inset 0 0 0 1px #ffffff24; pointer-events:none; }
	.counter { right:15px; }
	.distance { left:15px; }
	.distance :global(svg),.status :global(svg) { color:#ffda77; flex:none; }
	.identity { position:absolute; inset:auto 18px 18px; pointer-events:none; text-shadow:0 1px 6px #0008; }
	h2 { font-size:clamp(22px,7vw,32px); line-height:1.15; font-weight:750; text-overflow:ellipsis; white-space:nowrap; overflow:hidden; }
	.heading { display:flex; align-items:center; gap:10px; }
	.heading h2 { letter-spacing:-.035em; }
	.age { font-size:23px; font-weight:450; color:#fffdf3e6; }
	.identity p { pointer-events:auto; touch-action:pan-y; margin-top:8px; white-space:pre-wrap; overflow-wrap:anywhere; max-height:min(14dvh,100px); overflow-y:auto; font-size:15px; line-height:1.35; }
	.stamp { position:absolute; top:17%; left:6%; border:3px solid; border-radius:10px; padding:4px 12px; font-size:22px; font-weight:800; color:#60f3ba; background:#0009; transform:rotate(-10deg); pointer-events:none; }
	.stamp.left { left:auto; right:6%; transform:rotate(10deg); color:#ff7284; }
	.actions,.pair { display:flex; gap:10px; align-items:center; }
	.actions button,.pair button,.empty button { display:flex; justify-content:center; align-items:center; gap:6px; font-size:14px; font-weight:650; min-height:52px; border-radius:32px; flex:1; background:#292932; box-shadow:inset 0 0 0 1px #ffffff1c; }
	button:disabled { opacity:.45; }
	.actions .settings { flex:0 0 48px; min-height:48px; color:#ffe3a3; background:linear-gradient(150deg,#393842,#1b1b23); }
	.actions .block { color:#ff99ac; background:linear-gradient(135deg,#552139,#301821); box-shadow:inset 0 0 0 1px #ff819a44,0 5px 16px #0003; }
	.actions .send { color:#082f23; background:linear-gradient(125deg,#a4fbd9,#40d9ad); box-shadow:inset 0 1px 0 #ffffff96,0 5px 18px #40d9ad20; }
	.actions button:active { transform:scale(.96); }
	.status { display:flex; align-items:center; justify-content:center; gap:7px; color:#eee9f1; padding:1px 8px; font-size:14px; line-height:24px; text-align:center; }
	.status span { text-overflow:ellipsis; white-space:nowrap; overflow:hidden; }
	.status.warning { white-space:normal; line-height:18px; font-weight:600; }
	form,.empty { display:flex; flex-direction:column; gap:20px; padding:20px; border-radius:22px; background:color-mix(in srgb,currentColor 7%, transparent); }
	.empty { text-align:center; justify-content:center; align-items:center; }
	.empty button { flex:0; padding:0 24px; }
	form { overflow:auto; font-size:15px; background:linear-gradient(130deg,#2a2934,#191921); border:1px solid #ffffff1a; }
	textarea { display:block; width:100%; margin-top:8px; padding:12px; font-size:16px; border:1px solid #8889; background:transparent; border-radius:12px; resize:none; }
	.option { display:flex; align-items:center; gap:12px; }
	input { width:20px; height:20px; flex-shrink:0; accent-color:#ffce30; }
	.pair .apply { background:#ffce30; color:#111; }
	@keyframes arrive { from { opacity:.4; transform:scale(.97); } }
	@media (prefers-reduced-motion:reduce) { .card { animation:none; transition:none; } }
</style>
