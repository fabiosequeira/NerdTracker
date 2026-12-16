// The library tabs on the home page, and how an item maps to one.
//
// "Documentaries" is a *view*, not a type: documentaries are still stored as Movies or Shows (and
// their detail pages are the normal movie / show pages). The home page just files every movie or
// show whose genres include "Documentary" (TMDb's genre, for both films and series) under this tab
// instead of under Movies / Shows.
//
// Each user can switch tabs off in Settings (`me.hidden_tabs`). Switching Documentaries off files
// them under Movies / Shows again, so nothing in the library becomes unreachable by accident.

export type Endpoint =
	| 'movies'
	| 'shows'
	| 'animes'
	| 'games'
	| 'comics'
	| 'manga'
	| 'books'
	| 'audiobooks';

export interface LibraryTab {
	/** Used in the URL (`/?tab=documentaries`). */
	key: string;
	label: string;
	/** Plural used in messages ("No documentaries yet"). */
	noun: string;
	/** Where the items come from. */
	sources: Endpoint[];
	/** Search-result type that adds to this tab (for the empty-state hint). */
	catalog?: boolean;
}

export const LIBRARY: LibraryTab[] = [
	{ key: 'movies', label: 'Movies', noun: 'movies', sources: ['movies'] },
	{ key: 'shows', label: 'Shows', noun: 'shows', sources: ['shows'] },
	{ key: 'documentaries', label: 'Documentaries', noun: 'documentaries', sources: ['movies', 'shows'] },
	{ key: 'anime', label: 'Anime', noun: 'anime', sources: ['animes'] },
	{ key: 'games', label: 'Games', noun: 'games', sources: ['games'] },
	{ key: 'comics', label: 'Comics', noun: 'comics', sources: ['comics'] },
	{ key: 'manga', label: 'Manga', noun: 'manga', sources: ['manga'] },
	{ key: 'books', label: 'Books', noun: 'books', sources: ['books'], catalog: true },
	{ key: 'audiobooks', label: 'Audiobooks', noun: 'audiobooks', sources: ['audiobooks'], catalog: true }
];

/** The tabs a user sees, given the ones they switched off. Never empty. */
export function visibleTabs(hidden: string[] = []): LibraryTab[] {
	const tabs = LIBRARY.filter((t) => !hidden.includes(t.key));
	return tabs.length ? tabs : LIBRARY;
}

/** Every list these tabs need, once each. */
export function endpointsFor(tabs: LibraryTab[]): Endpoint[] {
	return [...new Set(tabs.flatMap((t) => t.sources))];
}

export function tabByKey(key: string | null | undefined, tabs: LibraryTab[] = LIBRARY): LibraryTab | undefined {
	if (!key) return undefined;
	const k = key.toLowerCase();
	// also accept the label / endpoint spellings ("Shows", "animes") so old links keep working
	return tabs.find((t) => t.key === k || t.label.toLowerCase() === k || (t.sources.length === 1 && t.sources[0] === k));
}

// TMDb names the genre "Documentary" (English). The prefix match also covers localized names
// ("Documentário", "Documental", "Documentaire") in case the API language ever changes.
const DOC_GENRE = /^document/i;

// Search results carry TMDb's genre id instead of its name.
const DOC_GENRE_ID = 99;

/** True for a movie / show (library item or search result) TMDb classifies as a documentary. */
export function isDocumentary(item: any): boolean {
	return (
		Array.isArray(item?.genres) &&
		item.genres.some((g: unknown) => g === DOC_GENRE_ID || (typeof g === 'string' && DOC_GENRE.test(g.trim())))
	);
}

/** Does `item` (from `endpoint`) belong in `tab`, when these are the visible `tabs`? */
export function belongsTo(tab: LibraryTab, endpoint: Endpoint, item: any, tabs: LibraryTab[]): boolean {
	if (!tab.sources.includes(endpoint)) return false;
	if (endpoint !== 'movies' && endpoint !== 'shows') return true;
	if (tab.key === 'documentaries') return isDocumentary(item);
	return !isDocumentary(item) || !tabs.some((t) => t.key === 'documentaries');
}

/** The visible tab an item is listed under, e.g. for a detail page's "back" link (else the first tab). */
export function tabFor(endpoint: Endpoint, item: any, tabs: LibraryTab[]): LibraryTab {
	return tabs.find((t) => belongsTo(t, endpoint, item ?? {}, tabs)) ?? tabs[0];
}

export function tabHref(tab: LibraryTab): string {
	return `/?tab=${tab.key}`;
}
