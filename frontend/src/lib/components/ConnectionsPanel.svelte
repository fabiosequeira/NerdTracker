<script lang="ts">
	// Settings: connect Steam / PSN / a jailbroken PS4 / RetroAchievements so their trophies show up on the games' pages.
	import { onMount } from 'svelte';
	import { connectAccount, disconnectAccount, listConnections, syncAccount, type Connection } from '$lib/trophies';
	import { formatTimestamp } from '$lib/media';
	import { toast } from '$lib/toast';

	type Field = { name: string; label: string; secret?: boolean; placeholder?: string; optional?: boolean; numeric?: boolean };
	const FIELDS: Record<string, Field[]> = {
		steam: [{ name: 'profile', label: 'Link to your Steam profile', placeholder: 'https://steamcommunity.com/id/yourname' }],
		psn: [{ name: 'npsso', label: 'NPSSO code', secret: true }],
		ps4: [
			{ name: 'address', label: "PS4's IP address", placeholder: '192.168.1.50', numeric: true },
			{ name: 'port', label: 'FTP port', placeholder: '2121', optional: true, numeric: true },
			{ name: 'user', label: 'User folder', placeholder: 'found by itself if the PS4 is on', optional: true }
		],
		retroachievements: [
			{ name: 'username', label: 'Username' },
			{ name: 'key', label: 'Web API key', secret: true }
		]
	};

	let list: Connection[] = [];
	let loadError = '';
	let open: string | null = null;
	let values: Record<string, string> = {};
	let busy = false;
	let formError = '';

	let timer: ReturnType<typeof setTimeout> | undefined;
	async function load() {
		clearTimeout(timer);
		try {
			list = await listConnections();
			loadError = '';
		} catch (err) {
			loadError = (err as Error).message;
		}
		// follow a running sync; otherwise there's nothing to wait for
		if (!destroyed && list.some((c) => c.account?.syncing != null)) timer = setTimeout(load, 4000);
	}
	let destroyed = false;
	onMount(() => {
		load();
		return () => {
			destroyed = true;
			clearTimeout(timer);
		};
	});

	function show(service: string | null) {
		open = service;
		values = {};
		formError = '';
	}

	async function connect(c: Connection) {
		busy = true;
		formError = '';
		try {
			const done = await connectAccount(c.service, values);
			show(null);
			toast(
				done.account?.offline_since
					? `${c.label} saved. The PS4 is off right now: its trophies are read the next time it's on.`
					: `${c.label} connected. Your trophies are being collected.`,
				'success',
				6000
			);
			await load();
		} catch (err) {
			formError = (err as Error).message;
		} finally {
			busy = false;
		}
	}

	async function act(job: () => Promise<unknown>) {
		try {
			await job();
		} catch (err) {
			toast((err as Error).message, 'error');
		}
		await load();
	}

	function disconnect(c: Connection) {
		if (confirm(`Disconnect ${c.label}? Trophies already collected stay, but won't be updated any more.`))
			act(() => disconnectAccount(c.service));
	}
</script>

<p class="text-sm text-gray-400">
	Connect your accounts and the trophies of your games appear on their pages. They're updated a few times a day.
</p>
{#if loadError}<p class="text-sm text-red-400" role="alert">{loadError}</p>{/if}

<ul class="divide-y divide-gray-700 overflow-hidden rounded-lg border border-gray-700">
	{#each list as c (c.service)}
		<li class="space-y-3 bg-gray-900/40 p-3">
			<div class="flex flex-wrap items-center justify-between gap-2">
				<div class="min-w-0">
					<p class="font-semibold">{c.label}</p>
					{#if c.account}
						<p class="text-xs text-gray-400">
							{c.account.name} · {c.account.games} games ·
							{#if c.account.syncing != null}<span class="text-blue-300">syncing{c.account.syncing ? ` ${c.account.syncing}` : ''}…</span>
							{:else if c.account.offline_since}<span title="Tried every 10 minutes">off or unreachable{c.account.last_sync_at ? ` · last read ${formatTimestamp(c.account.last_sync_at)}` : ''}</span>
							{:else}{c.account.last_sync_at ? `updated ${formatTimestamp(c.account.last_sync_at)}` : 'not updated yet'}{/if}
						</p>
					{:else if c.unavailable}<p class="text-xs text-gray-500">{c.unavailable}</p>
					{:else}<p class="text-xs text-gray-500">Not connected</p>{/if}
				</div>
				<div class="flex flex-wrap gap-2 text-sm">
					{#if c.account}
						{#if c.account.needs_login}
							<button type="button" on:click={() => show(c.service)} class="rounded-lg bg-blue-600 px-3 py-1.5 font-semibold hover:bg-blue-500">Connect again</button>
						{:else}
							<button type="button" disabled={c.account.syncing != null} on:click={() => act(() => syncAccount(c.service))} class="rounded-lg bg-gray-700 px-3 py-1.5 hover:bg-gray-600 disabled:opacity-50">Sync now</button>
						{/if}
						<button type="button" on:click={() => disconnect(c)} class="rounded-lg px-3 py-1.5 text-gray-300 hover:bg-gray-700">Disconnect</button>
					{:else if !c.unavailable && open !== c.service}
						<button type="button" on:click={() => show(c.service)} class="rounded-lg bg-blue-600 px-3 py-1.5 font-semibold hover:bg-blue-500">Connect</button>
					{/if}
				</div>
			</div>
			{#if c.account?.error}<p class="text-sm text-amber-300">{c.account.error}</p>{/if}

			{#if open === c.service}
				<form on:submit|preventDefault={() => connect(c)} class="space-y-3 text-sm">
					{#if c.service === 'steam'}
						<p class="text-gray-400">In Steam's privacy settings, “My profile” and “Game details” have to be Public.</p>
					{:else if c.service === 'psn'}
						<ol class="list-inside list-decimal space-y-1 text-gray-400">
							<li>Sign in at <a class="text-blue-400 hover:underline" href="https://www.playstation.com/" target="_blank" rel="noopener noreferrer">playstation.com</a>.</li>
							<li>In the same browser, open <a class="text-blue-400 hover:underline" href="https://ca.account.sony.com/api/v1/ssocookie" target="_blank" rel="noopener noreferrer">this Sony page</a>.</li>
							<li>Copy everything it shows and paste it here.</li>
						</ol>
						<p class="text-xs text-amber-300">
							This code signs in to your PSN account, so never share it with anyone else. It's used once and not kept;
							the login it gives is stored encrypted and lasts about two months. Sony has no official way for apps to do this.
						</p>
					{:else if c.service === 'ps4'}
						<ol class="list-inside list-decimal space-y-1 text-gray-400">
							<li>In GoldHEN's settings, turn on the FTP server.</li>
							<li>Find the console's IP address under Settings &gt; Network &gt; View Connection Status. Give it a fixed address in your router, so it doesn't change.</li>
							<li>The user folder is the 8-character name in <code class="text-gray-300">/user/home/</code> on the console. Leave it empty if only one user plays on it.</li>
						</ol>
						<p class="text-xs text-gray-400">
							The NerdTracker server reads the trophies over FTP whenever the PS4 is on (it checks every 10 minutes), so the server has to
							be on the same network as the console. It can be off now. Connect your PSN account too for trophy icons and the % of players.
						</p>
					{:else if c.service === 'retroachievements'}
						<p class="text-gray-400">
							Your web API key is on your <a class="text-blue-400 hover:underline" href="https://retroachievements.org/settings" target="_blank" rel="noopener noreferrer">RetroAchievements settings page</a>.
						</p>
					{/if}
					{#each FIELDS[c.service] ?? [] as f}
						<label class="block">
							<span class="mb-1 block text-gray-300">{f.label}{#if f.optional}<span class="text-gray-500"> (optional)</span>{/if}</span>
							<input
								type={f.secret ? 'password' : 'text'}
								inputmode={f.numeric ? 'decimal' : undefined}
								value={values[f.name] ?? ''}
								on:input={(e) => (values[f.name] = e.currentTarget.value)}
								placeholder={f.placeholder ?? ''}
								required={!f.optional}
								autocomplete="off"
								autocapitalize="none"
								spellcheck="false"
								class="w-full rounded-lg border border-gray-700 bg-gray-900 px-3 py-2 text-base focus:ring-2 focus:ring-blue-400 focus:outline-none sm:text-sm"
							/>
						</label>
					{/each}
					{#if formError}<p class="text-red-400" role="alert">{formError}</p>{/if}
					<div class="flex gap-2">
						<button type="submit" disabled={busy} class="rounded-lg bg-blue-600 px-4 py-2 font-semibold hover:bg-blue-500 disabled:opacity-60">{busy ? 'Connecting…' : 'Connect'}</button>
						<button type="button" on:click={() => show(null)} class="rounded-lg px-4 py-2 text-gray-300 hover:bg-gray-700">Cancel</button>
					</div>
				</form>
			{/if}
		</li>
	{/each}
</ul>
