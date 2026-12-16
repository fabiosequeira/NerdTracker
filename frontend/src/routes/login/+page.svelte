<script lang="ts">
	import { onMount } from 'svelte';
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { login, loadMe } from '$lib/auth';
	import ParticleBackground from '$lib/components/ParticleBackground.svelte';

	let username = $state('');
	let password = $state('');
	let error = $state('');
	let busy = $state(false);

	// only ever go back to a page of this site
	function nextUrl(): string {
		const n = page.url.searchParams.get('next') ?? '/';
		return n.startsWith('/') && !n.startsWith('//') ? n : '/';
	}

	onMount(async () => {
		try {
			if (await loadMe()) goto(nextUrl(), { replaceState: true }); // already logged in
		} catch {
			/* server down: just show the form */
		}
	});

	async function submit(e: SubmitEvent) {
		e.preventDefault();
		if (!username.trim() || !password) return;
		busy = true;
		error = '';
		try {
			await login(username, password);
			await goto(nextUrl(), { replaceState: true });
		} catch (err) {
			error = (err as Error).message;
			password = '';
		} finally {
			busy = false;
		}
	}
</script>

<svelte:head><title>Log in · NerdTracker</title></svelte:head>

<main class="relative flex min-h-[100dvh] items-center justify-center bg-gray-900 px-4 text-gray-100">
	<ParticleBackground />
	<div class="relative z-10 w-full max-w-sm">
		<h1 class="mb-8 text-center text-4xl font-bold text-blue-400 sm:text-5xl">NerdTracker</h1>
		<form onsubmit={submit} class="space-y-4 rounded-2xl border border-gray-700/70 bg-gray-800/90 p-6 shadow-2xl backdrop-blur">
			<label class="block">
				<span class="mb-1 block text-sm text-gray-300">Username</span>
				<input
					bind:value={username}
					name="username"
					autocomplete="username"
					autocapitalize="none"
					spellcheck="false"
					required
					class="w-full rounded-lg border border-gray-700 bg-gray-900 px-3 py-2.5 text-base focus:ring-2 focus:ring-blue-400 focus:outline-none"
				/>
			</label>
			<label class="block">
				<span class="mb-1 block text-sm text-gray-300">Password</span>
				<input
					bind:value={password}
					type="password"
					name="password"
					autocomplete="current-password"
					required
					class="w-full rounded-lg border border-gray-700 bg-gray-900 px-3 py-2.5 text-base focus:ring-2 focus:ring-blue-400 focus:outline-none"
				/>
			</label>
			{#if error}
				<p class="text-sm text-red-400" role="alert">{error}</p>
			{/if}
			<button type="submit" disabled={busy} class="w-full rounded-lg bg-blue-600 py-2.5 font-semibold hover:bg-blue-500 disabled:opacity-60">
				{busy ? 'Logging in…' : 'Log in'}
			</button>
		</form>
		<p class="mt-4 text-center text-xs text-gray-500">Accounts are created by the admin.</p>
	</div>
</main>
