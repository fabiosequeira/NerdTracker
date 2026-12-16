// Backup & restore moved into Settings (your library for everyone, the entire database for admins).
import { redirect } from '@sveltejs/kit';

export const load = () => {
	redirect(308, '/settings#backup');
};
