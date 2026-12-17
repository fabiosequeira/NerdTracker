<script lang="ts">
	// The options of a library tab's filters. Picking happens here; the home page applies them.
	import { createEventDispatcher } from 'svelte';
	import type { Facet, FacetView } from '$lib/filters';

	export let views: FacetView[];
	export let id = 'library-filters';

	const dispatch = createEventDispatcher<{ toggle: { facet: Facet; value: string }; clear: { facet: Facet } }>();

	const SHOWN = 12; // options per filter before "show more"
	let expanded: Record<string, boolean> = {};
	let queries: Record<string, string> = {};

	const fold = (v: string) => v.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();

	function optionsOf(view: FacetView, open: boolean, query: string) {
		let options = view.options;
		if (query.trim()) options = options.filter((o) => fold(o.value).includes(fold(query.trim())));
		else if (!open && options.length > SHOWN + 2) {
			// picked ones always stay visible
			options = options.filter((o, i) => i < SHOWN || o.picked);
		}
		return options;
	}
</script>

<div {id} class="rounded-xl border border-gray-700 bg-gray-800/80 p-3 shadow-lg backdrop-blur-md sm:p-4">
	{#if !views.length}
		<p class="text-sm text-gray-400">Nothing to filter by yet: your items here are all alike.</p>
	{/if}
	<div class="grid gap-x-8 gap-y-4 lg:grid-cols-2">
		{#each views as view (view.facet.key)}
			{@const f = view.facet}
			{@const picked = view.options.filter((o) => o.picked).length}
			{@const long = view.options.length > SHOWN + 2}
			{@const shown = optionsOf(view, expanded[f.key], queries[f.key] ?? '')}
			<fieldset class="min-w-0">
				<legend class="mb-1.5 flex w-full items-center gap-2 text-xs font-semibold uppercase tracking-wide text-gray-400">
					{f.label}
					{#if f.match === 'all' && picked > 1}<span class="font-normal normal-case tracking-normal text-gray-500">· has all of them</span>{/if}
					{#if picked}
						<button type="button" class="ml-auto font-normal normal-case tracking-normal text-blue-400 hover:underline" on:click={() => dispatch('clear', { facet: f })}>
							Clear
						</button>
					{/if}
				</legend>
				{#if f.searchable && long}
					<input
						type="search"
						bind:value={queries[f.key]}
						placeholder="Find {f.label.toLowerCase()}…"
						aria-label="Find {f.label.toLowerCase()}"
						class="mb-2 w-full max-w-xs rounded-lg border border-gray-700 bg-gray-900 px-2.5 py-1 text-sm text-gray-100 placeholder-gray-500 focus:outline-none focus:ring-2 focus:ring-blue-400"
					/>
				{/if}
				<div class="flex flex-wrap gap-1.5">
					{#each shown as o (o.value)}
						<button
							type="button"
							aria-pressed={o.picked}
							on:click={() => dispatch('toggle', { facet: f, value: o.value })}
							class="inline-flex max-w-full items-center gap-1.5 rounded-full border px-2.5 py-1 text-sm transition-colors
								{o.picked
								? 'border-blue-400 bg-blue-500/25 text-blue-50'
								: 'border-gray-600 bg-gray-900/60 text-gray-200 hover:border-gray-400 hover:bg-gray-700'}"
						>
							{#if o.picked}<span aria-hidden="true" class="text-blue-300">✓</span>{/if}
							<span class="truncate">{o.value}</span>
							<span class="text-xs tabular-nums {o.picked ? 'text-blue-200' : 'text-gray-500'}">{o.count}</span>
						</button>
					{:else}
						<p class="text-sm text-gray-500">No match.</p>
					{/each}
					{#if long && !(queries[f.key] ?? '').trim()}
						<button
							type="button"
							class="rounded-full px-2.5 py-1 text-sm text-blue-400 hover:bg-gray-700"
							on:click={() => (expanded = { ...expanded, [f.key]: !expanded[f.key] })}
						>
							{expanded[f.key] ? 'Show less' : `+${view.options.length - shown.length} more`}
						</button>
					{/if}
				</div>
			</fieldset>
		{/each}
	</div>
</div>
