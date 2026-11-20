<script lang="ts">
	// Card "Delete" button. Hover-reveal on mouse devices, but always visible on touch screens and
	// whenever it has keyboard focus (it used to be unreachable without a mouse).
	import { createEventDispatcher } from 'svelte';

	export let title = '';
	const dispatch = createEventDispatcher<{ click: void }>();
</script>

<button
	type="button"
	aria-label="Delete {title}"
	class="absolute top-2 right-2 z-10 rounded bg-red-600 px-2 py-1 text-sm text-white shadow transition group-focus-within:opacity-100 group-hover:opacity-100 hover:bg-red-500 focus-visible:opacity-100 [@media(hover:none)]:opacity-100 opacity-0"
	on:click|stopPropagation={() => dispatch('click')}>Delete</button
>
