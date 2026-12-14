<script lang="ts">
	// Tab bar with a sliding underline, shared by every detail page. Scrolls sideways on narrow
	// screens, re-measures on resize, and supports ←/→ keys.
	import { onMount, tick } from 'svelte';

	export let tabs: string[];
	export let active: string;
	export let label = 'Sections';

	let refs: (HTMLButtonElement | null)[] = [];
	let underline = '';
	let measured = false;

	function measure() {
		const el = refs[tabs.indexOf(active)];
		if (!el) return;
		underline = `width: ${el.offsetWidth}px; transform: translateX(${el.offsetLeft}px);`;
		el.scrollIntoView({ block: 'nearest', inline: 'nearest' });
	}

	$: if (tabs && active !== undefined) tick().then(measure);

	onMount(async () => {
		await tick();
		measure();
		requestAnimationFrame(() => (measured = true)); // no slide-in from 0 on first paint
	});

	function onKeydown(e: KeyboardEvent) {
		const i = tabs.indexOf(active);
		let next = -1;
		if (e.key === 'ArrowRight') next = (i + 1) % tabs.length;
		else if (e.key === 'ArrowLeft') next = (i - 1 + tabs.length) % tabs.length;
		else return;
		e.preventDefault();
		active = tabs[next];
		tick().then(() => refs[next]?.focus());
	}
</script>

<svelte:window on:resize={measure} />

<div
	role="tablist"
	aria-label={label}
	tabindex="-1"
	class="relative mb-4 flex gap-1 overflow-x-auto border-b border-gray-700 bg-gray-900 py-1 [scrollbar-width:none] sm:mb-6 sm:gap-4 sm:py-2 [&::-webkit-scrollbar]:hidden"
	on:keydown={onKeydown}
>
	{#each tabs as tab, i (tab)}
		<button
			bind:this={refs[i]}
			type="button"
			role="tab"
			aria-selected={active === tab}
			tabindex={active === tab ? 0 : -1}
			class="shrink-0 rounded-md px-3 py-2 font-semibold sm:px-4 whitespace-nowrap transition-colors duration-200 {active ===
			tab
				? 'text-white'
				: 'text-gray-400 hover:text-white'}"
			on:click={() => (active = tab)}
		>
			{tab}
		</button>
	{/each}

	<div
		aria-hidden="true"
		class="absolute bottom-0 left-0 h-1 rounded-full bg-blue-500 {measured
			? 'transition-all duration-300 motion-reduce:transition-none'
			: ''}"
		style={underline}
	></div>
</div>
