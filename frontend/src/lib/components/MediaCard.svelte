<script lang="ts">
	// Library card for Movies / Shows / Anime / Games / Comics / Manga. (Books and Audiobooks use
	// CatalogCard.) One component instead of six copy-pasted blocks, so the cards can't drift apart.
	import { createEventDispatcher } from 'svelte';
	import { cardImage, onImgError } from '$lib/img';
	import { formatScore } from '$lib/media';
	import DeleteButton from '$lib/components/DeleteButton.svelte';

	export let item: any;
	export let kind: 'movies' | 'shows' | 'animes' | 'games' | 'comics' | 'manga' = 'movies';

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
	$: genres = kind === 'comics' ? [] : (item.genres ?? []);
</script>

<div
	class="group relative transform cursor-pointer overflow-hidden rounded-xl bg-gray-800 shadow-lg transition duration-300 hover:scale-105 hover:shadow-2xl motion-reduce:transition-none motion-reduce:hover:scale-100"
>
	<a {href} tabindex="-1" aria-hidden="true">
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
	</a>

	<div class="space-y-1 p-4">
		<!-- the ::after makes the whole card clickable; the Delete button sits above it -->
		<a
			{href}
			class="line-clamp-2 block text-lg leading-snug font-bold after:absolute after:inset-0 after:content-[''] group-hover:text-blue-400"
			>{item.title}</a
		>
		{#if hasYear && item.year}<p class="text-sm text-gray-400">📆 {item.year}</p>{/if}
		{#if hasSeasons}
			{#if item.seasons}<p class="text-sm text-gray-400">📺 Seasons: {item.seasons}</p>{/if}
			{#if item.episodes}<p class="text-sm text-gray-400">🎬 Episodes: {item.episodes}</p>{/if}
		{/if}
		{#if kind === 'comics'}
			{#if item.count_of_issues}<p class="text-sm text-gray-400">#️⃣ Issues: {item.count_of_issues}</p>{/if}
			{#if item.publisher}<p class="line-clamp-1 text-sm text-gray-400">🏢 {item.publisher}</p>{/if}
		{:else if score}
			<p class="text-sm text-gray-400">⭐ {formatScore(score)}</p>
		{/if}
		{#if genres.length}
			<div class="mt-1 flex flex-wrap gap-1">
				{#each genres.slice(0, 3) as g}
					<span class="rounded bg-blue-600/80 px-2 py-0.5 text-xs">{g}</span>
				{/each}
			</div>
		{/if}
	</div>

	<DeleteButton title={item.title} on:click={() => dispatch('delete')} />
</div>
