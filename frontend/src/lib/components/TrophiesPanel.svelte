<script lang="ts">
	// The Trophies tab of a game: one section per platform it was played on.
	import { onMount } from 'svelte';
	import { getTrophies, linkTrophies, syncTrophies, trophyOptions, type Trophy, type TrophySection } from '$lib/trophies';
	import { formatTimestamp } from '$lib/media';

	export let gameId: string;

	let sections: TrophySection[] = [];
	let state: 'loading' | 'ok' | 'error' = 'loading';
	let syncing = false;
	let error = '';
	let filter: 'all' | 'earned' | 'missing' = 'all';
	let revealed = new Set<string>();

	// what could be there but was never asked for
	const unsynced = (s: TrophySection) => s.connected && !s.synced_at && !(s.link && !s.link.set_id);

	async function run(job: () => Promise<TrophySection[]>) {
		syncing = true;
		error = '';
		try {
			sections = await job();
		} catch (err) {
			error = (err as Error).message;
		} finally {
			syncing = false;
		}
	}

	onMount(async () => {
		try {
			sections = await getTrophies(gameId);
			state = 'ok';
		} catch (err) {
			error = (err as Error).message;
			state = 'error';
			return;
		}
		if (sections.some(unsynced)) run(() => syncTrophies(gameId));
	});

	// --- choosing the right game on the service --------------------------------------------------
	let choosing: string | null = null;
	let query = '';
	let options: { set_id: string; name: string }[] = [];
	let optionsError = '';
	let searching = false;
	let timer: ReturnType<typeof setTimeout>;
	let request = 0;

	function choose(system: string | null) {
		choosing = system;
		query = '';
		options = [];
		if (system) findOptions();
	}
	async function findOptions() {
		const mine = ++request;
		searching = true;
		optionsError = '';
		try {
			const found = await trophyOptions(gameId, choosing!, query);
			if (mine === request) options = found;
		} catch (err) {
			if (mine === request) optionsError = (err as Error).message;
		} finally {
			if (mine === request) searching = false;
		}
	}
	function onQuery() {
		clearTimeout(timer);
		timer = setTimeout(findOptions, 300);
	}
	function link(system: string, set_id: string | null) {
		choosing = null;
		run(() => linkTrophies(gameId, system, set_id));
	}

	// --- display -----------------------------------------------------------------------------------
	const GRADES = [
		['platinum', 'Platinum', 'text-sky-200', 'border-sky-300/70'],
		['gold', 'Gold', 'text-yellow-400', 'border-yellow-400/70'],
		['silver', 'Silver', 'text-gray-300', 'border-gray-300/60'],
		['bronze', 'Bronze', 'text-orange-400', 'border-orange-400/60']
	] as const;
	const gradeOf = (t: Trophy) => GRADES.find(([g]) => g === t.grade);

	const groupsOf = (trophies: Trophy[]) => [...new Set(trophies.map((t) => t.group))];
	const count = (trophies: Trophy[]) => trophies.filter((t) => t.earned).length;
	const shown = (trophies: Trophy[], f: typeof filter) =>
		f === 'all' ? trophies : trophies.filter((t) => t.earned === (f === 'earned'));
	const reveal = (key: string) => (revealed = new Set(revealed).add(key));
</script>

<div class="animate-fadeIn space-y-6">
	{#if state === 'loading'}
		<p class="rounded-lg bg-gray-800 p-6 text-gray-400" role="status">Loading trophies…</p>
	{:else if state === 'error'}
		<p class="rounded-lg bg-gray-800 p-6 text-red-400" role="alert">{error}</p>
	{:else}
		{#if error}<p class="rounded-lg border border-amber-700/50 bg-amber-900/30 p-3 text-sm text-amber-200" role="alert">{error}</p>{/if}
		{#if !sections.length}
			<p class="rounded-lg bg-gray-800 p-6 text-gray-400">Choose where you played this game, in the Details tab, to see its trophies.</p>
		{/if}

		{#each sections as s (s.system)}
			{@const total = s.trophies.length}
			{@const done = count(s.trophies)}
			<section class="space-y-4 rounded-lg bg-gray-800 p-4 shadow-lg sm:p-6" aria-labelledby="trophies-{s.system}">
				<div class="flex flex-wrap items-start justify-between gap-2">
					<div class="min-w-0">
						<h2 id="trophies-{s.system}" class="text-xl font-semibold">{s.label}</h2>
						{#if s.service}
							<p class="text-xs text-gray-400">
								{s.service_label}{s.link?.name ? ` · ${s.link.name}` : ''}{s.synced_at ? ` · updated ${formatTimestamp(s.synced_at)}` : ''}
							</p>
							{#if s.owned === false}
								<p class="mt-1 text-xs text-amber-400">This game isn't in your {s.service_label} library, so nothing you earned can be shown.</p>
							{/if}
						{/if}
					</div>
					{#if s.connected}
						<div class="flex gap-1 text-sm">
							{#if s.link?.set_id}
								<button type="button" disabled={syncing} on:click={() => run(() => syncTrophies(gameId))} class="rounded-lg px-2 py-1 text-blue-400 hover:bg-gray-700 disabled:opacity-50">{syncing ? 'Refreshing…' : 'Refresh'}</button>
							{/if}
							{#if s.link}
								<button type="button" disabled={syncing} on:click={() => choose(choosing === s.system ? null : s.system)} class="rounded-lg px-2 py-1 text-gray-400 hover:bg-gray-700 disabled:opacity-50">Wrong game?</button>
							{/if}
						</div>
					{/if}
				</div>

				{#if choosing === s.system}
					<div class="space-y-2 rounded-lg border border-gray-700 bg-gray-900/50 p-3">
						<label class="block text-sm">
							<span class="mb-1 block text-gray-300">Which {s.service_label} game is it?</span>
							<input type="search" bind:value={query} on:input={onQuery} placeholder="Search by name" class="w-full rounded-lg border border-gray-700 bg-gray-900 px-3 py-2 text-base focus:ring-2 focus:ring-blue-400 focus:outline-none sm:text-sm" />
						</label>
						{#if optionsError}<p class="text-sm text-red-400" role="alert">{optionsError}</p>
						{:else if !options.length}<p class="text-sm text-gray-400" role="status">{searching ? 'Searching…' : 'This account has no games for this platform.'}</p>{/if}
						<ul class="max-h-60 overflow-y-auto">
							{#each options as o (o.set_id)}
								<li><button type="button" on:click={() => link(s.system, o.set_id)} class="w-full rounded px-2 py-1.5 text-left text-sm hover:bg-gray-700 {o.set_id === s.link?.set_id ? 'text-blue-300' : ''}">{o.name}</button></li>
							{/each}
						</ul>
						<div class="flex flex-wrap gap-2 text-sm">
							<button type="button" on:click={() => link(s.system, null)} class="rounded-lg bg-gray-700 px-3 py-1.5 hover:bg-gray-600">It has no trophies there</button>
							<button type="button" on:click={() => choose(null)} class="rounded-lg px-3 py-1.5 text-gray-300 hover:bg-gray-700">Cancel</button>
						</div>
					</div>
				{/if}

				{#if total}
					<div class="space-y-2">
						<div class="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm">
							<span class="font-semibold">{done} of {total} <span class="font-normal text-gray-400">({Math.floor((done / total) * 100)}%)</span></span>
							{#each GRADES as [grade, name, color]}
								{@const all = s.trophies.filter((t) => t.grade === grade)}
								{#if all.length}<span class={color}>🏆 {name} {count(all)}/{all.length}</span>{/if}
							{/each}
						</div>
						<div class="h-2 overflow-hidden rounded-full bg-gray-700" role="progressbar" aria-label="{s.label} trophies earned" aria-valuemin="0" aria-valuemax={total} aria-valuenow={done}>
							<div class="h-full rounded-full bg-blue-500" style="width: {(done / total) * 100}%"></div>
						</div>
						<div class="flex gap-1 text-sm" role="group" aria-label="Show">
							{#each [['all', 'All'], ['earned', 'Earned'], ['missing', 'Missing']] as const as [key, name]}
								<button type="button" aria-pressed={filter === key} on:click={() => (filter = key)} class="rounded-lg px-3 py-1 {filter === key ? 'bg-blue-600 text-white' : 'text-gray-300 hover:bg-gray-700'}">{name}</button>
							{/each}
						</div>
					</div>

					{#each groupsOf(s.trophies) as group}
						{@const inGroup = s.trophies.filter((t) => t.group === group)}
						{@const visible = shown(inGroup, filter)}
						{#if visible.length}
							{#if group}<h3 class="pt-2 font-semibold">{group} <span class="text-sm font-normal text-gray-400">{count(inGroup)} of {inGroup.length}</span></h3>{/if}
							<ul class="grid grid-cols-1 gap-2 lg:grid-cols-2">
								{#each visible as t (t.id)}
									{@const grade = gradeOf(t)}
									{@const secret = t.hidden && !t.earned && !revealed.has(`${s.system}:${t.id}`)}
									<li class="flex gap-3 rounded-lg border p-3 {t.earned ? `bg-gray-700/60 ${grade?.[3] ?? 'border-blue-400/50'}` : 'border-gray-700 bg-gray-900/40'}">
										{#if t.icon && !secret}
											<img src={t.icon} alt="" loading="lazy" decoding="async" class="h-14 w-14 shrink-0 rounded-md bg-gray-800 object-cover {t.earned ? '' : 'opacity-50 grayscale'}" />
										{:else}
											<div class="flex h-14 w-14 shrink-0 items-center justify-center rounded-md bg-gray-800 text-2xl {t.earned ? '' : 'opacity-50 grayscale'}" aria-hidden="true">{secret ? '🔒' : '🏆'}</div>
										{/if}
										<div class="min-w-0 flex-1 text-sm">
											{#if secret}
												<p class="font-semibold text-gray-400">Hidden trophy</p>
												<button type="button" on:click={() => reveal(`${s.system}:${t.id}`)} class="text-blue-400 hover:underline">Show it</button>
											{:else}
												<p class="font-semibold break-words {t.earned ? '' : 'text-gray-400'}">{t.name}</p>
												<p class="break-words {t.earned ? 'text-gray-300' : 'text-gray-500'}">{t.description}</p>
											{/if}
											<p class="mt-1 flex flex-wrap gap-x-3 text-xs text-gray-400">
												{#if grade}<span class="font-semibold {grade[2]}">{grade[1]}</span>{/if}
												{#if t.points != null}<span>{t.points} points</span>{/if}
												{#if t.rarity != null}<span>{t.rarity}% of players</span>{/if}
												{#if t.earned}<span class="text-green-400">✓ {t.earned_at ? formatTimestamp(t.earned_at) : 'Earned'}{t.hardcore ? ' · hardcore' : ''}</span>
												{:else}<span class="sr-only">Not earned</span>{/if}
											</p>
										</div>
									</li>
								{/each}
							</ul>
						{/if}
					{/each}
					{#if !shown(s.trophies, filter).length}<p class="text-sm text-gray-400">{filter === 'earned' ? 'None earned yet.' : 'You have them all!'}</p>{/if}
				{:else if !s.service}
					<p class="text-sm text-gray-400">No trophies for this platform.</p>
				{:else if !s.connected}
					<p class="text-sm text-gray-400"><a href="/settings#accounts" class="text-blue-400 hover:underline">Connect your {s.service_label} account</a> in Settings to see them here.</p>
				{:else if s.link && !s.link.set_id}
					<p class="text-sm text-gray-400">You said this game has no trophies here.</p>
				{:else if syncing}
					<p class="text-sm text-gray-400" role="status">Getting your trophies from {s.service_label}…</p>
				{:else if s.synced_at}
					<p class="text-sm text-gray-400">This game has no trophies on {s.service_label}.</p>
				{:else if !s.link && choosing !== s.system}
					<p class="text-sm text-gray-400">
						Couldn't tell which of your {s.service_label} games this is.
						<button type="button" on:click={() => choose(s.system)} class="text-blue-400 hover:underline">Choose it</button>
					</p>
				{/if}
			</section>
		{/each}
	{/if}
</div>
