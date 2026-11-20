<script lang="ts">
	// Fullscreen image viewer shared by the Movie / Show / Anime / Game pages. Esc closes, ←/→
	// navigate, clicking the backdrop closes, focus moves in and returns to where it was, and the
	// page behind doesn't scroll.
	import { createEventDispatcher, onMount } from 'svelte';

	export let images: string[] = [];
	export let index = 0;
	export let alt = 'Image';

	const dispatch = createEventDispatcher<{ close: void }>();
	let closeBtn: HTMLButtonElement;

	const close = () => dispatch('close');
	const prev = () => (index = (index - 1 + images.length) % images.length);
	const next = () => (index = (index + 1) % images.length);

	function onKey(e: KeyboardEvent) {
		if (e.key === 'Escape') close();
		else if (images.length > 1 && e.key === 'ArrowLeft') prev();
		else if (images.length > 1 && e.key === 'ArrowRight') next();
	}

	onMount(() => {
		const previouslyFocused = document.activeElement as HTMLElement | null;
		const overflow = document.body.style.overflow;
		document.body.style.overflow = 'hidden';
		closeBtn?.focus();
		return () => {
			document.body.style.overflow = overflow;
			previouslyFocused?.focus?.();
		};
	});
</script>

<svelte:window on:keydown={onKey} />

<!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_noninteractive_element_interactions -->
<div
	class="fixed inset-0 z-50 flex items-center justify-center bg-black/90"
	role="dialog"
	aria-modal="true"
	aria-label="Image viewer"
	tabindex="-1"
	on:click|self={close}
>
	<button
		bind:this={closeBtn}
		type="button"
		class="absolute top-4 right-4 rounded-full px-3 text-3xl text-white hover:bg-white/10"
		aria-label="Close"
		on:click={close}>×</button
	>
	{#if images.length > 1}
		<button
			type="button"
			class="absolute left-2 rounded-full px-3 pb-1 text-4xl text-white hover:bg-white/10 md:left-4"
			aria-label="Previous image"
			on:click={prev}>‹</button
		>
	{/if}

	<img
		src={images[index]}
		alt="{alt} ({index + 1} of {images.length})"
		class="max-h-[90vh] max-w-[90vw] rounded-lg object-contain shadow-lg"
	/>

	{#if images.length > 1}
		<button
			type="button"
			class="absolute right-2 rounded-full px-3 pb-1 text-4xl text-white hover:bg-white/10 md:right-4"
			aria-label="Next image"
			on:click={next}>›</button
		>
		<p class="absolute bottom-4 text-sm text-gray-300" aria-hidden="true">
			{index + 1} / {images.length}
		</p>
	{/if}
</div>
