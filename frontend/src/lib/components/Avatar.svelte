<script lang="ts">
	// Round profile picture; initials on a colour picked from the username when there's no picture.
	import { avatarSrc } from '$lib/api';

	export let user: { username: string; display_name?: string; avatar_url?: string | null } | null;
	/** Tailwind size classes, e.g. "h-10 w-10 text-sm". */
	export let size = 'h-10 w-10 text-sm';

	const COLORS = ['bg-blue-600', 'bg-emerald-600', 'bg-violet-600', 'bg-rose-600', 'bg-amber-600', 'bg-cyan-600', 'bg-fuchsia-600', 'bg-teal-600'];
	$: name = user?.display_name || user?.username || '?';
	$: initials = name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]).join('').toUpperCase() || '?';
	$: color = COLORS[[...(user?.username ?? '')].reduce((h, ch) => (h * 31 + ch.charCodeAt(0)) >>> 0, 7) % COLORS.length];
	$: src = avatarSrc(user?.avatar_url);
	let failed = false;
	$: src, (failed = false);
</script>

{#if src && !failed}
	<img {src} alt="" class="{size} shrink-0 rounded-full object-cover bg-gray-700" on:error={() => (failed = true)} />
{:else}
	<span class="{size} {color} inline-flex shrink-0 select-none items-center justify-center rounded-full font-semibold text-white" aria-hidden="true">
		{initials}
	</span>
{/if}
