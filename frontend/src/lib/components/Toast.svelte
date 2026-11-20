<script lang="ts">
	import { fly } from 'svelte/transition';
	import { toasts, dismiss } from '$lib/toast';

	const styles = {
		success: 'border-green-600/60 text-green-100',
		error: 'border-red-600/60 text-red-100',
		info: 'border-gray-600 text-gray-100'
	};
	const icons = { success: '✅', error: '❌', info: 'ℹ️' };
</script>

<div
	class="pointer-events-none fixed inset-x-0 bottom-4 z-[60] flex flex-col items-center gap-2 px-4"
>
	{#each $toasts as t (t.id)}
		<div
			transition:fly={{ y: 16, duration: 150 }}
			role={t.kind === 'error' ? 'alert' : 'status'}
			class="pointer-events-auto flex max-w-md items-start gap-3 rounded-lg border bg-gray-800 px-4 py-3 text-sm shadow-xl {styles[t.kind]}"
		>
			<span aria-hidden="true">{icons[t.kind]}</span>
			<span class="min-w-0 break-words">{t.message}</span>
			<button
				type="button"
				class="-mr-1 ml-1 text-gray-400 hover:text-white"
				aria-label="Dismiss"
				on:click={() => dismiss(t.id)}>×</button
			>
		</div>
	{/each}
</div>
