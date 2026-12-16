<script lang="ts">
	import '../app.css';
	import favicon from '$lib/assets/favicon.svg';
	import Toast from '$lib/components/Toast.svelte';
	import AvatarMenu from '$lib/components/AvatarMenu.svelte';
	import { afterNavigate, goto } from '$app/navigation';
	import { navigating, page } from '$app/state';
	import { trackNavigation } from '$lib/nav';
	import { setUnauthorizedHandler } from '$lib/api';
	import { forgetSession } from '$lib/auth';
	import { toast } from '$lib/toast';

	let { children } = $props();

	afterNavigate(trackNavigation);

	// Session expired / revoked (logged out elsewhere, password reset, account deleted):
	// forget it and go to the login page, coming back here afterwards.
	let redirecting = false;
	setUnauthorizedHandler(() => {
		if (redirecting || page.url.pathname === '/login') return;
		redirecting = true;
		forgetSession();
		toast('Your session ended. Please log in again.', 'info');
		// if this happened while opening a page, come back to that page, not the one we were leaving
		const url = navigating.to?.url ?? page.url;
		const next = url.pathname + url.search;
		goto(next === '/' ? '/login' : `/login?next=${encodeURIComponent(next)}`, { replaceState: true }).finally(
			() => (redirecting = false)
		);
	});
</script>

<svelte:head>
	<link rel="icon" href={favicon} type="image/svg+xml" />
</svelte:head>

<div class="relative">
	{#if page.url.pathname !== '/login'}
		<AvatarMenu />
	{/if}
	{@render children?.()}
</div>
<Toast />
