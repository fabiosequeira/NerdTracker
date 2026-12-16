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

	// swipe left / right on touch screens (vertical swipes are ignored)
	let touchX = 0;
	let touchY = 0;
	function onTouchStart(e: TouchEvent) {
		touchX = e.touches[0].clientX;
		touchY = e.touches[0].clientY;
	}
	function onTouchEnd(e: TouchEvent) {
		if (images.length < 2) return;
		const dx = e.changedTouches[0].clientX - touchX;
		const dy = e.changedTouches[0].clientY - touchY;
		if (Math.abs(dx) > 50 && Math.abs(dx) > Math.abs(dy) * 1.5) (dx < 0 ? next : prev)();
	}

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
	class="fixed inset-0 z-[70] flex items-center justify-center bg-black/90"
	role="dialog"
	aria-modal="true"
	aria-label="Image viewer"
	tabindex="-1"
	on:click|self={close}
	on:touchstart|passive={onTouchStart}
	on:touchend={onTouchEnd}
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
			class="absolute left-1 z-10 rounded-full bg-black/40 px-3 pb-1 text-4xl text-white hover:bg-white/10 max-sm:top-auto max-sm:bottom-3 md:left-4"
			aria-label="Previous image"
			on:click={prev}>‹</button
		>
	{/if}

	<img
		src={images[index]}
		alt="{alt} ({index + 1} of {images.length})"
		draggable="false"
		class="max-h-[85vh] max-w-[94vw] rounded-lg object-contain shadow-lg select-none sm:max-h-[90vh] sm:max-w-[90vw]"
	/>

	{#if images.length > 1}
		<button
			type="button"
			class="absolute right-1 z-10 rounded-full bg-black/40 px-3 pb-1 text-4xl text-white hover:bg-white/10 max-sm:top-auto max-sm:bottom-3 md:right-4"
			aria-label="Next image"
			on:click={next}>›</button
		>
		<p class="absolute bottom-6 text-sm text-gray-300 sm:bottom-4" aria-hidden="true">
			{index + 1} / {images.length}
		</p>
	{/if}
</div>
