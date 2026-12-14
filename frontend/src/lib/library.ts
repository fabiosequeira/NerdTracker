// The library tabs on the home page, and how an item maps to one.
//
// "Documentaries" is a *view*, not a type: documentaries are still stored as Movies or Shows (and
// their detail pages are the normal movie / show pages). The home page just files every movie or
// show whose genres include "Documentary" (TMDb's genre, for both films and series) under this tab
// instead of under Movies / Shows.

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

/** Every list the home page has to fetch, once each. */
export const ENDPOINTS: Endpoint[] = [...new Set(LIBRARY.flatMap((t) => t.sources))];

export const DEFAULT_TAB = LIBRARY[0];

export function tabByKey(key: string | null | undefined): LibraryTab | undefined {
	if (!key) return undefined;
	const k = key.toLowerCase();
	// also accept the label / endpoint spellings ("Shows", "animes") so old links keep working
	return LIBRARY.find((t) => t.key === k || t.label.toLowerCase() === k || (t.sources.length === 1 && t.sources[0] === k));
}

// TMDb names the genre "Documentary" (English). The prefix match also covers localized names
// ("Documentário", "Documental", "Documentaire") in case the API language ever changes.
const DOC_GENRE = /^document/i;

/** True for a movie / show TMDb classifies as a documentary. */
export function isDocumentary(item: any): boolean {
	return Array.isArray(item?.genres) && item.genres.some((g: unknown) => typeof g === 'string' && DOC_GENRE.test(g.trim()));
}

/** Does `item` (from `endpoint`) belong in `tab`? */
export function belongsTo(tab: LibraryTab, endpoint: Endpoint, item: any): boolean {
	if (!tab.sources.includes(endpoint)) return false;
	if (endpoint !== 'movies' && endpoint !== 'shows') return true;
	return tab.key === 'documentaries' ? isDocumentary(item) : !isDocumentary(item);
}

/** The tab an item is listed under, e.g. for a detail page's "back" link. */
export function tabFor(endpoint: Endpoint, item?: any): LibraryTab {
	return LIBRARY.find((t) => belongsTo(t, endpoint, item ?? {})) ?? DEFAULT_TAB;
}

export function tabHref(tab: LibraryTab): string {
	return `/?tab=${tab.key}`;
}
