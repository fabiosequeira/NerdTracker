<script lang="ts">
	// "Where did you play it?" Shows the systems the game came out on; "Other platforms" shows the rest.
	// More than one can be picked.
	import { systems, type GameSystem } from '$lib/games';

	/** Keys of the systems the game came out on. */
	export let suggested: string[] = [];
	export let selected: string[] = [];

	let showAll = false;

	const toggle = (key: string) =>
		(selected = selected.includes(key) ? selected.filter((k) => k !== key) : [...selected, key]);

	// What is offered up front also includes what was already picked when the picker opened.
	const initial = selected;
	$: upFront = new Set([...suggested, ...initial]);

	$: groups = (
		[
			['native', 'PC & PlayStation', 'Steam, Epic or PSN trophies'],
			['retro', 'Retro', 'RetroAchievements'],
			['other', 'Anything else', 'Xbox, Switch, GOG… no trophies']
		] as const
	).map(([group, label, hint]) => ({
		label,
		hint,
		items: $systems.filter(
			(s: GameSystem) => s.group === group && (showAll || group === 'other' || upFront.has(s.key) || selected.includes(s.key))
		)
	}));
</script>

<div class="space-y-3">
	{#if !$systems.length}<p class="text-sm text-gray-400" role="status">Loading platforms…</p>{/if}
	{#each groups as { label, hint, items }}
		{#if items.length}
			<fieldset>
				<legend class="mb-1.5 text-xs text-gray-400">
					<span class="font-semibold text-gray-300">{label}</span> · {hint}
				</legend>
				<div class="flex flex-wrap gap-2">
					{#each items as s (s.key)}
						{@const on = selected.includes(s.key)}
						<button
							type="button"
							aria-pressed={on}
							on:click={() => toggle(s.key)}
							class="rounded-lg border px-3 py-2 text-sm font-medium transition-colors {on
								? 'border-blue-400 bg-blue-600 text-white'
								: 'border-gray-600 bg-gray-700/60 text-gray-200 hover:border-gray-500 hover:bg-gray-700'}"
						>
							{s.label}
						</button>
					{/each}
				</div>
			</fieldset>
		{/if}
	{/each}
	<button type="button" class="py-1 text-sm text-blue-400 hover:underline" aria-expanded={showAll} on:click={() => (showAll = !showAll)}>
		{showAll ? 'Show fewer platforms' : 'Not listed? Show all platforms'}
	</button>
</div>
