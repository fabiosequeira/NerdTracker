<script lang="ts">
	// Season picker + episode list, shared by the Show and Anime pages.
	import { tmdb, onImgError } from '$lib/img';
	import { formatDate } from '$lib/media';

	type Episode = {
		season: number;
		episode: number;
		title?: string | null;
		overview?: string | null;
		air_date?: string | null;
		still?: string | null;
	};

	export let episodes: Episode[] = [];

	let selectedSeason: number | null = null;

	$: grouped = episodes
		.slice()
		.sort((a, b) => a.season - b.season || a.episode - b.episode)
		.reduce<Record<number, Episode[]>>((acc, ep) => {
			(acc[ep.season] ??= []).push(ep);
			return acc;
		}, {});

	// "Specials" (season 0) go last
	$: seasons = Object.keys(grouped)
		.map(Number)
		.sort((a, b) => (a === 0 ? 1 : b === 0 ? -1 : a - b));

	// default to season 1 (or the first available) and recover if the selection disappears
	$: if (seasons.length && (selectedSeason === null || !seasons.includes(selectedSeason))) {
		selectedSeason = seasons.includes(1) ? 1 : seasons[0];
	}

	$: current = selectedSeason !== null ? (grouped[selectedSeason] ?? []) : [];

	const code = (ep: Episode) =>
		`S${String(ep.season).padStart(2, '0')}E${String(ep.episode).padStart(2, '0')}`;
</script>

{#if seasons.length > 0}
	<div class="rounded-lg bg-gray-800 p-4 shadow-lg sm:p-6">
		<div class="mb-4 flex items-center justify-between gap-4">
			<select
				bind:value={selectedSeason}
				aria-label="Season"
				class="rounded border border-gray-600 bg-gray-700 px-3 py-2 text-white"
			>
				{#each seasons as season}
					<option value={season}>{season === 0 ? 'Specials' : `Season ${season}`}</option>
				{/each}
			</select>
			<span class="text-sm text-gray-400">
				{current.length}
				{current.length === 1 ? 'episode' : 'episodes'}
			</span>
		</div>

		<ul class="space-y-4">
			{#each current as ep (`${ep.season}-${ep.episode}`)}
				<li class="flex gap-4 rounded-lg bg-gray-700 p-3 transition hover:bg-gray-600 sm:p-4">
					{#if ep.still}
						<img
							loading="lazy"
							decoding="async"
							on:error={(e) => onImgError(e, ep.still)}
							src={tmdb(ep.still, 'w300')}
							alt=""
							class="h-20 w-32 shrink-0 rounded object-cover"
						/>
					{:else}
						<div
							class="flex h-20 w-32 shrink-0 items-center justify-center rounded bg-gray-600 text-xs text-gray-300"
						>
							No image
						</div>
					{/if}

					<div class="min-w-0 flex-1">
						<h3 class="font-semibold text-white">{code(ep)} — {ep.title || 'Untitled'}</h3>
						<p class="line-clamp-2 text-sm text-gray-300">
							{ep.overview || 'No description available.'}
						</p>
						<p class="mt-2 text-xs text-gray-400">
							{formatDate(ep.air_date) || 'Unknown date'}
						</p>
					</div>
				</li>
			{/each}
		</ul>
	</div>
{:else}
	<div class="rounded-lg bg-gray-800 p-6 text-center text-gray-400">No episodes available.</div>
{/if}
