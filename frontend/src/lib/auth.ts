// Who is logged in.
import { writable, get } from 'svelte/store';
import { apiFetch, clearListCache, errorMessage, getToken, setToken } from '$lib/api';

export interface Me {
	id: string;
	username: string;
	display_name: string;
	is_admin: boolean;
	is_owner: boolean;
	avatar_url: string | null;
	/** Keys of the library tabs this user switched off ($lib/library). Empty = all on. */
	hidden_tabs?: string[];
}

export const me = writable<Me | null>(null);

/** The logged-in user (asks the API once, then remembers). null = not logged in.
 *  Throws if the server can't be reached, so a server hiccup doesn't log you out. */
export async function loadMe(fetchFn: typeof fetch = fetch): Promise<Me | null> {
	const known = get(me);
	if (known) return known;
	if (!getToken()) return null;
	const res = await apiFetch('/auth/me', {}, fetchFn);
	if (res.status === 401) {
		setToken(null);
		return null;
	}
	if (!res.ok) throw new Error(`The server answered ${res.status}`);
	const user: Me = await res.json();
	me.set(user);
	return user;
}

export async function login(username: string, password: string): Promise<Me> {
	const res = await apiFetch('/auth/login', {
		method: 'POST',
		headers: { 'Content-Type': 'application/json' },
		body: JSON.stringify({ username, password })
	});
	if (!res.ok) throw new Error(await errorMessage(res, "Couldn't log in. Is the server reachable?"));
	const { token, user } = await res.json();
	forgetSession(); // nothing from a previous session survives
	setToken(token);
	me.set(user);
	return user;
}

/** Local part of logging out: no token, no user, no cached library. */
export function forgetSession() {
	setToken(null);
	me.set(null);
	clearListCache();
	try {
		sessionStorage.removeItem('nt:tab');
		sessionStorage.removeItem('nt:sort');
	} catch {
		/* storage unavailable */
	}
}

export async function logout() {
	try {
		if (getToken()) await apiFetch('/auth/logout', { method: 'POST' });
	} catch {
		/* offline: the token is forgotten locally anyway */
	}
	forgetSession();
}
