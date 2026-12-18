// Trophies of a game and the accounts they come from. The server stores everything; the browser only
// ever talks to our own API.
import { apiFetch, errorMessage } from '$lib/api';

export interface Connection {
	service: string;
	label: string;
	/** Why it can't be connected on this server, or null. */
	unavailable: string | null;
	account: {
		name: string;
		games: number;
		error: string | null;
		needs_login: boolean;
		last_sync_at: string | null;
		/** A console that hasn't answered since then (it's off); null = it answered last time. */
		offline_since: string | null;
		/** null = not syncing, "" = starting, "3 of 40" */
		syncing: string | null;
	} | null;
}

export interface Trophy {
	id: string;
	name: string;
	description: string;
	icon: string | null;
	/** DLC name; "" = base game */
	group: string;
	hidden: boolean;
	grade: 'platinum' | 'gold' | 'silver' | 'bronze' | null;
	points: number | null;
	/** % of players who have it */
	rarity: number | null;
	earned: boolean;
	earned_at: string | null;
	hardcore: boolean;
}

/** One platform the game was played on. */
export interface TrophySection {
	system: string;
	label: string;
	service: string | null;
	service_label: string | null;
	connected: boolean;
	link: { set_id: string | null; name: string; manual: boolean } | null;
	/** Steam only: whether the linked game is in the account's library (null = not known yet). */
	owned: boolean | null;
	synced_at: string | null;
	trophies: Trophy[];
}

async function call<T>(path: string, fallback: string, method = 'GET', body?: unknown): Promise<T> {
	let res: Response;
	try {
		res = await apiFetch(path, {
			method,
			...(body === undefined ? {} : { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
		});
	} catch {
		throw new Error("Couldn't reach the server. Check your connection.");
	}
	if (!res.ok) throw new Error(await errorMessage(res, fallback));
	return res.json();
}

export const listConnections = () => call<Connection[]>('/connections/', "Couldn't load your accounts.");
export const connectAccount = (service: string, fields: Record<string, string>) =>
	call<Connection>(`/connections/${service}`, "Couldn't connect the account.", 'POST', fields);
export const disconnectAccount = (service: string) =>
	call<Connection>(`/connections/${service}`, "Couldn't disconnect the account.", 'DELETE');
export const syncAccount = (service: string) =>
	call(`/connections/${service}/sync`, "Couldn't start the sync.", 'POST');

export const getTrophies = (gameId: string) =>
	call<TrophySection[]>(`/games/${gameId}/trophies`, "Couldn't load the trophies.");
export const syncTrophies = (gameId: string) =>
	call<TrophySection[]>(`/games/${gameId}/trophies/sync`, "Couldn't refresh the trophies.", 'POST');
export const trophyOptions = (gameId: string, system: string, q: string) =>
	call<{ set_id: string; name: string }[]>(
		`/games/${gameId}/trophies/options?${new URLSearchParams({ system, q })}`,
		"Couldn't load the list."
	);
export const linkTrophies = (gameId: string, system: string, set_id: string | null) =>
	call<TrophySection[]>(`/games/${gameId}/trophies/link`, "Couldn't save that.", 'PUT', { system, set_id });
