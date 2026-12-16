<script lang="ts">
	// Back arrow for detail pages. Goes back in history when we came from the library (so you land on
	// the same tab, at the same scroll position), otherwise links to the item's tab.
	import { backToLibrary } from '$lib/nav';
	import { me } from '$lib/auth';
	import { tabFor, tabHref, visibleTabs, type Endpoint } from '$lib/library';

	export let endpoint: Endpoint;
	export let item: any = null;
	/** 'overlay': round arrow over a hero image. 'link': text link. */
	export let variant: 'overlay' | 'link' = 'overlay';

	$: tab = tabFor(endpoint, item, visibleTabs($me?.hidden_tabs));
	$: href = tabHref(tab);
</script>

{#if variant === 'overlay'}
	<a
		{href}
		aria-label="Back to {tab.noun}"
		on:click={backToLibrary}
		class="absolute top-3 left-3 z-30 rounded-full bg-black/55 p-2.5 backdrop-blur-sm transition hover:bg-black/75 md:top-6 md:left-6"
	>
		<svg xmlns="http://www.w3.org/2000/svg" class="h-6 w-6 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor" aria-hidden="true">
			<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 19l-7-7 7-7" />
		</svg>
	</a>
{:else}
	<a {href} on:click={backToLibrary} class="inline-flex items-center gap-1 py-2 text-sm text-blue-400 hover:underline">
		← Back to {tab.label}
	</a>
{/if}
