<script lang="ts">
	import { page } from '$app/state';
</script>

<svelte:head><title>{page.status} · NerdTracker</title></svelte:head>

<main
	class="flex min-h-screen flex-col items-center justify-center gap-4 bg-gray-900 p-6 text-center text-gray-100"
>
	<p class="text-6xl font-bold text-blue-400">{page.status}</p>
	<p class="text-gray-300">
		{page.status === 404 ? "This page doesn't exist." : (page.error?.message ?? 'Something went wrong.')}
	</p>
	<a href="/" class="text-blue-400 hover:underline">← Back to NerdTracker</a>
</main>
