<script lang="ts">
	// Profile picture in the top-right corner of every page, with the account menu.
	import { goto } from '$app/navigation';
	import { me, logout } from '$lib/auth';
	import Avatar from './Avatar.svelte';

	let open = false;
	let root: HTMLDivElement;
	let button: HTMLButtonElement;

	function close(focusButton = false) {
		open = false;
		if (focusButton) button?.focus();
	}

	function onWindowClick(e: MouseEvent) {
		if (open && root && !root.contains(e.target as Node)) close();
	}

	function onKey(e: KeyboardEvent) {
		if (open && e.key === 'Escape') close(true);
	}

	async function doLogout() {
		close();
		await logout();
		goto('/login', { replaceState: true });
	}
</script>

<svelte:window on:click={onWindowClick} on:keydown={onKey} />

{#if $me}
	<div bind:this={root} class="absolute top-3 right-3 z-[55] sm:top-5 sm:right-5">
		<button
			bind:this={button}
			type="button"
			aria-haspopup="menu"
			aria-expanded={open}
			aria-label="Account menu for {$me.display_name}"
			on:click={() => (open = !open)}
			class="block rounded-full ring-2 ring-gray-900/60 transition hover:ring-blue-400 focus-visible:ring-blue-400 focus-visible:outline-none"
		>
			<Avatar user={$me} size="h-10 w-10 text-sm sm:h-11 sm:w-11" />
		</button>

		{#if open}
			<div
				role="menu"
				class="absolute right-0 mt-2 w-60 overflow-hidden rounded-xl border border-gray-700 bg-gray-800 shadow-2xl"
			>
				<div class="flex items-center gap-3 border-b border-gray-700 px-4 py-3">
					<Avatar user={$me} size="h-9 w-9 text-xs" />
					<div class="min-w-0">
						<p class="truncate font-semibold text-gray-100">{$me.display_name}</p>
						<p class="truncate text-xs text-gray-400">@{$me.username}{$me.is_admin ? ' · admin' : ''}</p>
					</div>
				</div>
				<a href="/settings" role="menuitem" on:click={() => close()} class="block px-4 py-3 text-sm text-gray-200 hover:bg-gray-700 focus:bg-gray-700 focus:outline-none">
					Settings
				</a>
				<button type="button" role="menuitem" on:click={doLogout} class="block w-full px-4 py-3 text-left text-sm text-gray-200 hover:bg-gray-700 focus:bg-gray-700 focus:outline-none">
					Log out
				</button>
			</div>
		{/if}
	</div>
{/if}
