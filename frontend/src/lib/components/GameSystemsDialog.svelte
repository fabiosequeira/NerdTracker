<script lang="ts">
	// Asks where a game was played: when adding one, and from a game's page to change the answer.
	// A native <dialog>: the browser handles focus, Esc and staying above everything else.
	import { createEventDispatcher, onMount } from 'svelte';
	import { fetchSuggested } from '$lib/games';
	import GameSystemPicker from './GameSystemPicker.svelte';

	export let igdbId: number;
	export let title: string;
	export let year: number | null = null;
	export let cover: string | null = null;
	/** Systems already known to have the game; the complete list is looked up and added. */
	export let suggested: string[] = [];
	export let selected: string[] = [];
	export let action = 'Save';
	/** Does the saving. Throws an Error with a readable message if it fails. */
	export let save: (systems: string[]) => Promise<void>;

	const dispatch = createEventDispatcher<{ close: void }>();
	let dialog: HTMLDialogElement;
	let busy = false;
	let error = '';

	onMount(() => {
		dialog.showModal();
		const overflow = document.body.style.overflow;
		document.body.style.overflow = 'hidden';
		fetchSuggested(igdbId).then((found) => (suggested = [...new Set([...suggested, ...found])]));
		return () => (document.body.style.overflow = overflow);
	});

	async function submit() {
		busy = true;
		error = '';
		try {
			await save(selected);
		} catch (err) {
			error = err instanceof TypeError ? "Couldn't reach the server. Check your connection." : (err as Error).message;
		} finally {
			busy = false;
		}
	}
</script>

<!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_noninteractive_element_interactions -->
<dialog
	bind:this={dialog}
	aria-labelledby="systems-h"
	on:close={() => dispatch('close')}
	on:click|self={() => dialog.close()}
	class="m-auto w-[calc(100%-1.5rem)] max-w-lg rounded-2xl border border-gray-700 bg-gray-800 p-0 text-left text-gray-100 shadow-2xl backdrop:bg-black/70"
>
	<form on:submit|preventDefault={submit} class="flex max-h-[85dvh] flex-col">
		<div class="flex items-center gap-3 border-b border-gray-700 p-4">
			{#if cover}<img src={cover} alt="" class="h-16 w-12 shrink-0 rounded bg-gray-700 object-cover" />{/if}
			<div class="min-w-0">
				<h2 id="systems-h" class="text-lg font-semibold">Where did you play it?</h2>
				<p class="truncate text-sm text-gray-400">{title}{year ? ` (${year})` : ''}</p>
			</div>
		</div>

		<div class="space-y-3 overflow-y-auto p-4">
			<p class="text-xs text-gray-400">
				Pick the version you played, or several. A PS4 copy played on a PS5 counts as PS4.
			</p>
			<GameSystemPicker {suggested} bind:selected />
		</div>

		<div class="border-t border-gray-700 p-4">
			{#if error}<p class="mb-3 text-sm text-red-400" role="alert">{error}</p>{/if}
			<div class="flex justify-end gap-2">
				<button type="button" on:click={() => dialog.close()} class="rounded-lg px-4 py-2 text-sm text-gray-300 hover:bg-gray-700">Cancel</button>
				<button type="submit" disabled={busy || !selected.length} class="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold hover:bg-blue-500 disabled:opacity-50">
					{busy ? 'Saving…' : action}
				</button>
			</div>
		</div>
	</form>
</dialog>
