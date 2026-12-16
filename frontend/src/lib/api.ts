// Single place for the API base URL and for talking to the API.
export const API_BASE = 'https://ntbck.fabioserver.xyz'; // PRODUCTION
// export const API_BASE = 'http://127.0.0.1:8000'; // LOCAL

// --- Login token ----------------------------------------------------------------------------------
// The API identifies you by a random token it gave you at login (Authorization: Bearer ...).
// It lives in localStorage, so you stay logged in across visits until you log out (or 90 days unused).
const TOKEN_KEY = 'nt:token';

export function getToken(): string | null {
	try {
		return localStorage.getItem(TOKEN_KEY);
	} catch {
		return null;
	}
}

export function setToken(token: string | null) {
	try {
		if (token) localStorage.setItem(TOKEN_KEY, token);
		else localStorage.removeItem(TOKEN_KEY);
	} catch {
		/* storage unavailable */
	}
}

let onUnauthorized: (() => void) | null = null;
/** The root layout registers what happens when the session has expired: back to the login page. */
export function setUnauthorizedHandler(fn: () => void) {
	onUnauthorized = fn;
}

/** fetch() for the API: adds the login token, and handles an expired / revoked session in one place. */
export async function apiFetch(path: string, init: RequestInit = {}, fetchFn: typeof fetch = fetch): Promise<Response> {
	const headers = new Headers(init.headers);
	const token = getToken();
	if (token) headers.set('Authorization', `Bearer ${token}`);
	const res = await fetchFn(`${API_BASE}${path}`, { ...init, headers });
	if (res.status === 401 && token && !path.startsWith('/auth/login')) onUnauthorized?.();
	return res;
}

/** Full URL of a profile picture ("/users/<id>/avatar?v=3" from the API), or null. */
export function avatarSrc(avatarUrl?: string | null): string | null {
	return avatarUrl ? `${API_BASE}${avatarUrl}` : null;
}

/** Used by the detail pages' `load` functions so data starts loading on link hover/touch. */
export async function loadItem(fetchFn: typeof fetch, endpoint: string, id: string) {
	try {
		const res = await apiFetch(`/${endpoint}/${id}`, {}, fetchFn);
		if (!res.ok) throw new Error(`Failed to fetch ${endpoint}/${id}`);
		return await res.json();
	} catch (err) {
		console.error(err);
		return null;
	}
}

// --- Library lists: tiny in-memory stale-while-revalidate cache -------------------------------
// Coming back to the home page (e.g. from a detail page) shows the last-known lists instantly,
// then refreshes them in the background. Cleared on login / logout / restore, so one person's
// library is never shown to the next.
const listCache = new Map<string, any[]>();

export function getCachedList(endpoint: string): any[] | undefined {
	return listCache.get(endpoint);
}

export function setCachedList(endpoint: string, items: any[]) {
	listCache.set(endpoint, items);
}

export async function fetchList(endpoint: string): Promise<any[]> {
	const res = await apiFetch(`/${endpoint}/`);
	if (!res.ok) throw new Error(`Failed to fetch ${endpoint}`);
	const data = await res.json();
	listCache.set(endpoint, data);
	return data;
}

export function clearListCache() {
	listCache.clear();
}

/** Turn an error response into a readable message (FastAPI's {"detail": ...}). */
export async function errorMessage(res: Response, fallback: string): Promise<string> {
	try {
		const body = await res.json();
		if (typeof body.detail === 'string') return body.detail;
		if (Array.isArray(body.detail) && body.detail[0]?.msg) return String(body.detail[0].msg).replace(/^Value error, /, '');
	} catch {
		/* not JSON */
	}
	return fallback;
}
