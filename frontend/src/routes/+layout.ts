// The app runs in the browser only: everything on screen belongs to the logged-in user, and the
// login lives in the browser (see $lib/api.ts), so there is nothing useful to render on the server.
import { error, redirect } from '@sveltejs/kit';
import { loadMe } from '$lib/auth';
import type { LayoutLoad } from './$types';

export const ssr = false;

const PUBLIC = new Set(['/login']);

export const load: LayoutLoad = async ({ url, fetch }) => {
	if (PUBLIC.has(url.pathname)) return {};
	let user;
	try {
		user = await loadMe(fetch);
	} catch {
		error(503, "Can't reach the NerdTracker server right now. Try again in a moment.");
	}
	if (!user) {
		const next = url.pathname + url.search;
		redirect(307, next === '/' ? '/login' : `/login?next=${encodeURIComponent(next)}`);
	}
	return {};
};
