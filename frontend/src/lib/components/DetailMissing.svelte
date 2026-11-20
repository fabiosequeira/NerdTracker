<script lang="ts">
	// Shown on a detail page when its item couldn't be loaded (deleted, bad id, server down).
	export let label = 'item';
</script>

<div class="relative z-10 mx-auto max-w-xl space-y-4 p-10 text-center">
	<p class="text-2xl">😕 Couldn't load this {label}</p>
	<p class="text-gray-400">It may have been removed, or the server is unreachable.</p>
	<a href="/" class="inline-block text-blue-400 hover:underline">← Back to NerdTracker</a>
</div>
