<script lang="ts">
	// Library card for Movies / Shows / Anime / Games / Comics / Manga. (Books and Audiobooks use
	// CatalogCard.) One component instead of six copy-pasted blocks, so the cards can't drift apart.
	import { createEventDispatcher } from 'svelte';
	import { cardImage, onImgError } from '$lib/img';
	import { formatScore } from '$lib/media';
	import DeleteButton from '$lib/components/DeleteButton.svelte';

	export let item: any;
	export let kind: 'movies' | 'shows' | 'animes' | 'games' | 'comics' | 'manga' = 'movies';
	/** Small label on the poster, e.g. "Film" / "Series" in the Documentaries tab. */
	export let badge = '';

	const dispatch = createEventDispatcher<{ delete: void }>();

	const PLACEHOLDER = {
		movies: '🎬',
		shows: '📺',
		animes: '🍥',
		games: '🎮',
		comics: '💥',
		manga: '📕'
	};

	$: href = `/${kind}/${item._id}`;
	$: image = kind === 'games' ? (item.cover ?? item.poster) : item.poster;
	$: score = kind === 'manga' ? item.average_score : item.rating;
	$: hasYear = kind === 'movies' || kind === 'games' || kind === 'comics' || kind === 'manga';
	$: hasSeasons = kind === 'shows' || kind === 'animes';
	// in the Documentaries tab every item is a documentary, so that chip would just be noise
	$: genres = (kind === 'comics' ? [] : (item.genres ?? [])).filter(
		(g: string) => !(badge && /^document/i.test(g))
	);
</script>

<div
	class="group relative transform cursor-pointer overflow-hidden rounded-xl bg-gray-800 shadow-lg transition duration-300 hover:scale-105 hover:shadow-2xl active:scale-[0.98] motion-reduce:transition-none motion-reduce:hover:scale-100"
>
	<a {href} tabindex="-1" aria-hidden="true" class="relative block">
		{#if image}
			<img
				src={cardImage(image)}
				on:error={(e) => onImgError(e, image)}
				loading="lazy"
				decoding="async"
				alt=""
				class="aspect-[2/3] w-full bg-gray-700 object-cover"
			/>
		{:else}
			<div
				class="flex aspect-[2/3] w-full items-center justify-center bg-gradient-to-br from-gray-700 to-gray-900 text-5xl"
			>
				{PLACEHOLDER[kind]}
			</div>
		{/if}
		{#if badge}
			<span
				class="absolute bottom-2 left-2 rounded-md bg-black/70 px-1.5 py-0.5 text-[11px] font-semibold tracking-wide text-gray-100 uppercase backdrop-blur-sm"
				>{badge}</span
			>
		{/if}
	</a>

	<div class="space-y-0.5 p-2.5 sm:space-y-1 sm:p-4">
		<!-- the ::after makes the whole card clickable; the Delete button sits above it -->
		<a
			{href}
			class="line-clamp-2 block text-sm leading-snug font-bold sm:text-lg after:absolute after:inset-0 after:content-[''] group-hover:text-blue-400"
			>{item.title}</a
		>
		{#if hasYear && item.year}<p class="text-xs text-gray-400 sm:text-sm">📆 {item.year}</p>{/if}
		{#if hasSeasons}
			{#if item.seasons}<p class="text-xs text-gray-400 sm:text-sm">📺 Seasons: {item.seasons}</p>{/if}
			{#if item.episodes}<p class="text-xs text-gray-400 sm:text-sm">🎬 Episodes: {item.episodes}</p>{/if}
		{/if}
		{#if kind === 'comics'}
			{#if item.count_of_issues}<p class="text-xs text-gray-400 sm:text-sm">#️⃣ Issues: {item.count_of_issues}</p>{/if}
			{#if item.publisher}<p class="line-clamp-1 text-xs text-gray-400 sm:text-sm">🏢 {item.publisher}</p>{/if}
		{:else if score}
			<p class="text-xs text-gray-400 sm:text-sm">⭐ {formatScore(score)}</p>
		{/if}
		{#if genres.length}
			<div class="mt-1 hidden flex-wrap gap-1 sm:flex">
				{#each genres.slice(0, 3) as g}
					<span class="rounded bg-blue-600/80 px-2 py-0.5 text-xs">{g}</span>
				{/each}
			</div>
		{/if}
	</div>

	<DeleteButton title={item.title} on:click={() => dispatch('delete')} />
</div>
