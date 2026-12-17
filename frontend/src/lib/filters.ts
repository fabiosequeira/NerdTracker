// The filters of each library tab. They work on the lists the home page already loaded, so nothing
// is asked from the server. Their options come from the user's own items ("Action (12)"), so a
// filter that would show nothing is never offered.
//
// Every filter is a set of values an item has. Ranges ("Rating 7+") give an item every step it
// reaches (an 8.1 has "6+", "7+" and "8+"), so they work like everything else.
import { itemYear, languageName, recordingLabel } from '$lib/media';
import type { Endpoint } from '$lib/library';

export interface Facet {
	key: string;
	label: string;
	values: (item: any, endpoint: Endpoint, ctx: FilterContext) => string[];
	/** 'all': an item needs every picked value (genres); 'any': one is enough (platforms). */
	match?: 'any' | 'all';
	/** Only one value at a time (ranges). */
	single?: boolean;
	/** Options in this order instead of most common first. */
	order?: string[];
	/** Long lists (authors, series) get a search box. */
	searchable?: boolean;
}

export interface FilterContext {
	/** Game system key -> label ("ps4" -> "PS4"). */
	systemLabel: (key: string) => string;
}

/** Picked values per facet key. */
export type Picked = Record<string, string[]>;

const list = (v: unknown): string[] => (Array.isArray(v) ? v.filter((x) => typeof x === 'string' && x.trim()) : []);

function decade(item: any): string[] {
	const y = itemYear(item);
	return y ? [`${Math.floor(y / 10) * 10}s`] : [];
}
const DECADES = Array.from({ length: 15 }, (_, i) => `${2020 - i * 10}s`);

/** Steps reached by a score on a 0-10 scale. */
function atLeast(score: number | null | undefined, steps: number[]): string[] {
	if (score == null || score <= 0) return [];
	return steps.filter((s) => score >= s).map((s) => `${s}+`);
}
const SCORE_STEPS = [9, 8, 7, 6, 5];
const scoreOrder = SCORE_STEPS.map((s) => `${s}+`);

function rating(label: string, score: (item: any) => number | null | undefined): Facet {
	return { key: 'rating', label, single: true, order: scoreOrder, values: (i) => atLeast(score(i), SCORE_STEPS) };
}

function myRating(): Facet {
	const order = ['★★★★★', '★★★★+', '★★★+', 'Not rated'];
	return {
		key: 'mine', label: 'My rating', single: true, order,
		values: (i) => {
			const r = i.personal_rating;
			if (r == null) return ['Not rated'];
			return [r >= 5 && '★★★★★', r >= 4 && '★★★★+', r >= 3 && '★★★+'].filter(Boolean) as string[];
		}
	};
}

function buckets(key: string, label: string, value: (item: any) => number | null | undefined, steps: [number, string][]): Facet {
	// steps: [upper limit (exclusive), label], the last one catches everything above
	return {
		key, label, single: true, order: steps.map(([, l]) => l),
		values: (i) => {
			const v = value(i);
			if (!v || v <= 0) return [];
			return [(steps.find(([max]) => v < max) ?? steps[steps.length - 1])[1]];
		}
	};
}

const genres = (exclude?: RegExp): Facet => ({
	key: 'genre', label: 'Genres', match: 'all',
	values: (i) => list(i.genres).filter((g) => !exclude || !exclude.test(g))
});
const yearFacet: Facet = { key: 'decade', label: 'Released', order: DECADES, values: decade };
const running: Facet = {
	key: 'status', label: 'Status', order: ['Still running', 'Ended'],
	values: (i) => (i.in_production == null ? [] : [i.in_production ? 'Still running' : 'Ended'])
};

const COUNTRIES: Record<string, string> = { JP: 'Japan', KR: 'Korea (manhwa)', CN: 'China (manhua)', TW: 'Taiwan' };

export const FACETS: Record<string, Facet[]> = {
	movies: [
		genres(),
		yearFacet,
		rating('Rating', (i) => i.rating),
		buckets('length', 'Length', (i) => i.runtime, [[90, 'Under 1h30'], [120, '1h30 – 2h'], [150, '2h – 2h30'], [Infinity, 'Over 2h30']])
	],
	shows: [genres(), running, yearFacet, rating('Rating', (i) => i.rating)],
	documentaries: [
		{ key: 'type', label: 'Type', order: ['Films', 'Series'], values: (_, e) => [e === 'movies' ? 'Films' : 'Series'] },
		genres(/^document/i),
		yearFacet,
		rating('Rating', (i) => i.rating)
	],
	anime: [genres(), running, yearFacet, rating('Rating', (i) => i.rating)],
	games: [
		{ key: 'played', label: 'Played on', values: (i, _, ctx) => list(i.played_on).map(ctx.systemLabel) },
		{ key: 'platform', label: 'Released on', searchable: true, values: (i) => list(i.platforms) },
		genres(),
		{ key: 'mode', label: 'Game modes', match: 'all', values: (i) => list(i.game_modes) },
		yearFacet,
		rating('Rating', (i) => (i.rating == null ? null : i.rating / 10))
	],
	comics: [
		{ key: 'publisher', label: 'Publisher', searchable: true, values: (i) => (i.publisher ? [i.publisher] : []) },
		yearFacet
	],
	manga: [
		genres(),
		{ key: 'country', label: 'Origin', values: (i) => (i.country_of_origin ? [COUNTRIES[i.country_of_origin] ?? i.country_of_origin] : []) },
		yearFacet,
		rating('Score', (i) => (i.average_score == null ? null : i.average_score / 10))
	],
	books: [
		myRating(),
		genres(),
		{ key: 'author', label: 'Authors', searchable: true, values: (i) => list(i.authors) },
		{ key: 'series', label: 'Series', searchable: true, values: (i) => (i.series?.name ? [i.series.name] : []) },
		{ key: 'language', label: 'Language', values: (i) => (i.language ? [languageName(i.language)] : []) },
		buckets('length', 'Length', (i) => i.page_count, [[200, 'Under 200 pages'], [400, '200 – 400 pages'], [700, '400 – 700 pages'], [Infinity, 'Over 700 pages']]),
		yearFacet
	],
	audiobooks: [
		myRating(),
		genres(),
		{ key: 'author', label: 'Authors', searchable: true, values: (i) => list(i.authors) },
		{ key: 'narrator', label: 'Narrators', searchable: true, values: (i) => list(i.narrators) },
		{ key: 'series', label: 'Series', searchable: true, values: (i) => (i.series?.name ? [i.series.name] : []) },
		{ key: 'recording', label: 'Recording', values: (i) => (i.recording_type ? [recordingLabel(i.recording_type)] : []) },
		{ key: 'language', label: 'Language', values: (i) => (i.language ? [languageName(i.language)] : []) },
		buckets('length', 'Length', (i) => i.runtime_minutes, [[300, 'Under 5h'], [600, '5h – 10h'], [1200, '10h – 20h'], [Infinity, 'Over 20h']]),
		yearFacet
	]
};

export interface Entry {
	item: any;
	endpoint: Endpoint;
}

export interface Option {
	value: string;
	count: number;
	picked: boolean;
}

export interface FacetView {
	facet: Facet;
	options: Option[];
}

function passes(values: Set<string>, picked: string[], facet: Facet): boolean {
	if (!picked.length) return true;
	return facet.match === 'all' ? picked.every((p) => values.has(p)) : picked.some((p) => values.has(p));
}

/**
 * The entries that pass every picked filter, and each facet's options with how many entries an
 * option would leave (counted with the other facets' picks, so the numbers are what you'd get).
 */
export function applyFilters(entries: Entry[], facets: Facet[], picked: Picked, ctx: FilterContext) {
	const valuesOf = entries.map((e) => facets.map((f) => new Set(f.values(e.item, e.endpoint, ctx))));
	const ok = valuesOf.map((vals) => facets.map((f, j) => passes(vals[j], picked[f.key] ?? [], f)));
	const result = entries.filter((_, i) => ok[i].every(Boolean));

	const views: (FacetView | null)[] = facets.map((facet, j) => {
		const mine = picked[facet.key] ?? [];
		const counts = new Map<string, number>();
		const all = new Set<string>();
		let without = 0;
		valuesOf.forEach((vals, i) => {
			vals[j].forEach((v) => all.add(v));
			if (!vals[j].size) without++;
			// the others have to pass; this one too when picks narrow each other down ('all')
			const others = ok[i].every((pass, k) => k === j || pass);
			if (!others || (facet.match === 'all' && !ok[i][j])) return;
			vals[j].forEach((v) => counts.set(v, (counts.get(v) ?? 0) + 1));
		});
		const options = [...all]
			.map((value) => ({ value, count: counts.get(value) ?? 0, picked: mine.includes(value) }))
			.filter((o) => o.count > 0 || o.picked);
		if (facet.order) {
			const at = (v: string) => (facet.order!.indexOf(v) + 1 || 999);
			options.sort((a, b) => at(a.value) - at(b.value) || a.value.localeCompare(b.value));
		} else {
			options.sort((a, b) => b.count - a.count || a.value.localeCompare(b.value));
		}
		// it can only narrow things down if the items differ: two values, or one that some lack
		const useful = all.size > 1 || (all.size === 1 && without > 0) || mine.length > 0;
		return useful ? { facet, options } : null;
	});
	return { result, views: views.filter((v): v is FacetView => v !== null) };
}

export function toggle(picked: Picked, facet: Facet, value: string): Picked {
	const mine = picked[facet.key] ?? [];
	const next = mine.includes(value) ? mine.filter((v) => v !== value) : facet.single ? [value] : [...mine, value];
	const out = { ...picked, [facet.key]: next };
	if (!next.length) delete out[facet.key];
	return out;
}

export const pickedCount = (picked: Picked) => Object.values(picked).reduce((n, v) => n + v.length, 0);
