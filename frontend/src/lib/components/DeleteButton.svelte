<script lang="ts">
	// Card delete button. Hover-reveal on mouse devices; on touch screens it's always there, but as a
	// small, quiet icon in the corner (a red "Delete" on every poster was loud and easy to hit by
	// accident while scrolling). Always visible when it has keyboard focus. Deleting still asks first.
	import { createEventDispatcher } from 'svelte';

	export let title = '';
	const dispatch = createEventDispatcher<{ click: void }>();
</script>

<button
	type="button"
	aria-label="Delete {title}"
	title="Delete"
	class="absolute top-1.5 right-1.5 z-10 flex h-8 w-8 items-center justify-center rounded-full bg-black/60 text-gray-200 opacity-0 shadow backdrop-blur-sm transition group-focus-within:opacity-100 group-hover:opacity-100 hover:bg-red-600 hover:text-white focus-visible:opacity-100 active:bg-red-600 sm:top-2 sm:right-2 [@media(hover:none)]:opacity-80"
	on:click|stopPropagation|preventDefault={() => dispatch('click')}
>
	<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="h-4 w-4" aria-hidden="true">
		<path d="M3 6h18M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2m3 0v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6" />
		<path d="M10 11v6M14 11v6" />
	</svg>
</button>
