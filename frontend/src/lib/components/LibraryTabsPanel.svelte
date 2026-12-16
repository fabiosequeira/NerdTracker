<script lang="ts">
	// Settings: which library tabs you see. Every switch saves by itself. Hiding a tab never deletes
	// anything: its items are back as soon as the tab is.
	import { apiFetch, errorMessage } from '$lib/api';
	import { me } from '$lib/auth';
	import { LIBRARY } from '$lib/library';
	import { toast } from '$lib/toast';

	let hidden: string[] = $me?.hidden_tabs ?? [];
	let saving = false;

	$: visibleCount = LIBRARY.filter((t) => !hidden.includes(t.key)).length;

	async function toggle(key: string) {
		const isHidden = hidden.includes(key);
		if (!isHidden && visibleCount === 1) return; // at least one tab stays on
		hidden = isHidden ? hidden.filter((k) => k !== key) : [...hidden, key];
		if (saving) return; // the running save below picks this change up
		saving = true;
		try {
			// one request at a time, so quick clicks can't be saved out of order
			let sent: string[];
			do {
				sent = hidden;
				const res = await apiFetch('/auth/me', {
					method: 'PATCH',
					headers: { 'Content-Type': 'application/json' },
					body: JSON.stringify({ hidden_tabs: sent })
				});
				if (!res.ok) throw new Error(await errorMessage(res, "Couldn't save your tabs."));
				me.set(await res.json());
			} while (sent !== hidden);
		} catch (err) {
			hidden = $me?.hidden_tabs ?? []; // back to what is actually saved
			toast(err instanceof TypeError ? "Couldn't save your tabs. Check your connection." : (err as Error).message, 'error');
		} finally {
			saving = false;
		}
	}
</script>

<p class="text-sm text-gray-400">
	Turn off what you don't track. It disappears from your home page and from search. Nothing is deleted: turn a tab back on
	and its items are still there.
</p>

<ul class="grid grid-cols-1 gap-x-6 sm:grid-cols-2">
	{#each LIBRARY as tab (tab.key)}
		{@const on = !hidden.includes(tab.key)}
		{@const last = on && visibleCount === 1}
		<li>
			<button
				type="button"
				role="switch"
				aria-checked={on}
				aria-disabled={last}
				on:click={() => toggle(tab.key)}
				class="flex w-full items-center justify-between gap-3 rounded-lg px-2 py-2.5 text-left text-sm hover:bg-gray-700/50 focus-visible:ring-2 focus-visible:ring-blue-400 focus-visible:outline-none {last
					? 'cursor-not-allowed'
					: ''}"
			>
				<span class={on ? 'text-gray-100' : 'text-gray-400'}>{tab.label}</span>
				<span
					aria-hidden="true"
					class="relative h-6 w-11 shrink-0 rounded-full transition-colors motion-reduce:transition-none {on
						? 'bg-blue-600'
						: 'bg-gray-600'} {last ? 'opacity-50' : ''}"
				>
					<span
						class="absolute top-0.5 left-0.5 h-5 w-5 rounded-full bg-white transition-transform motion-reduce:transition-none {on
							? 'translate-x-5'
							: ''}"
					></span>
				</span>
			</button>
		</li>
	{/each}
</ul>

<p class="text-xs text-gray-500" aria-live="polite">
	{#if visibleCount === 1}
		At least one tab has to stay on.
	{:else if hidden.includes('documentaries')}
		With Documentaries off, your documentaries are listed under Movies and Shows.
	{/if}
</p>
