// Where a game was played. The list itself lives in the API (backend/app/core/game_systems.py);
// a game stores the keys in `played_on`.
import { writable } from 'svelte/store';
import { apiFetch } from '$lib/api';

export interface GameSystem {
	key: string;
	label: string;
	group: 'native' | 'retro' | 'other';
	achievements: 'steam' | 'epic' | 'psn' | 'retroachievements' | null;
}

// Fetched the first time something subscribes; tried again by the next subscriber if that failed.
export const systems = writable<GameSystem[]>([], (set) => {
	if (!loading) {
		loading = fetchSystems();
		loading.catch(() => (loading = null));
	}
	loading.then(set, (err) => console.error(err));
});
let loading: Promise<GameSystem[]> | null = null;

async function fetchSystems(): Promise<GameSystem[]> {
	const res = await apiFetch('/games/systems');
	if (!res.ok) throw new Error(`Failed to fetch game systems (${res.status})`);
	return res.json();
}

/** Labels for a game's `played_on` (the key itself while the list is loading). */
export function systemLabels(keys: string[] | null | undefined, all: GameSystem[]): string[] {
	return (keys ?? []).map((k) => all.find((s) => s.key === k)?.label ?? k);
}

/** Systems any version of this game came out on; [] if that can't be found out. */
export async function fetchSuggested(igdbId: number): Promise<string[]> {
	try {
		const res = await apiFetch(`/igdb/game/${igdbId}/systems`);
		return res.ok ? await res.json() : [];
	} catch {
		return [];
	}
}
