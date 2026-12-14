<script lang="ts">
	import '../app.css';
	import favicon from '$lib/assets/favicon.svg';
	import Toast from '$lib/components/Toast.svelte';
	import { afterNavigate } from '$app/navigation';
	import { trackNavigation } from '$lib/nav';

	let { children } = $props();

	afterNavigate(trackNavigation);
</script>

<svelte:head>
	<link rel="icon" href={favicon} type="image/svg+xml" />
</svelte:head>

{@render children?.()}
<Toast />
