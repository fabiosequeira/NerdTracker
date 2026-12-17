<script lang="ts">
  import { onMount, tick } from "svelte";
  import { browser } from "$app/environment";
  import { page } from "$app/stores";
  import { goto } from "$app/navigation";
  import SearchBar from "$lib/components/SearchBar.svelte";
  import ParticleBackground from "$lib/components/ParticleBackground.svelte";
  import MediaCard from "$lib/components/MediaCard.svelte";
  import CatalogCard from "$lib/components/CatalogCard.svelte";
  import FilterPanel from "$lib/components/FilterPanel.svelte";
  import { FACETS, applyFilters, pickedCount, toggle, type Facet, type FilterContext, type Picked } from "$lib/filters";
  import { systems, type GameSystem } from "$lib/games";
  import { apiFetch, fetchList, getCachedList, setCachedList } from "$lib/api";
  import { me } from "$lib/auth";
  import { belongsTo, endpointsFor, tabByKey, visibleTabs, type Endpoint, type LibraryTab } from "$lib/library";
  import { releaseKey } from "$lib/media";
  import { toast } from "$lib/toast";

  type SortKey = "release" | "rating" | "title" | "added" | "author" | "runtime";
  type Entry = { item: any; endpoint: Endpoint };
  type TabFilters = { search: string; picked: Picked };

  // The tabs this user kept on in Settings. Fixed while this page is open: the user is loaded before
  // it renders, and coming back from Settings opens it anew.
  const tabs = visibleTabs($me?.hidden_tabs);

  let lists: Partial<Record<Endpoint, any[]>> = {};
  let status: Partial<Record<Endpoint, "loading" | "ok" | "error">> = {};

  // Show the last-known list instantly when we have one (e.g. coming back from a detail page),
  // then refresh it in the background.
  async function fetchData(endpoint: Endpoint) {
    const cached = getCachedList(endpoint);
    if (cached) lists = { ...lists, [endpoint]: cached };
    try {
      const data = await fetchList(endpoint);
      lists = { ...lists, [endpoint]: data };
      status = { ...status, [endpoint]: "ok" };
    } catch (e) {
      console.error(e);
      status = { ...status, [endpoint]: "error" };
    }
  }

  // Browser only. During SSR these requests used to fire from the web container as well,
  // and their results were thrown away. Movies and Shows feed two tabs each but are fetched once.
  if (browser) endpointsFor(tabs).forEach((e) => fetchData(e));

  async function deleteItem(item: any, endpoint: Endpoint) {
    const id = item._id || item.id;
    if (!id) return toast("Couldn't delete: this item has no ID.", "error");
    if (!confirm(`Remove "${item.title}" from your library?`)) return;
    try {
      const res = await apiFetch(`/${endpoint}/${id}`, { method: "DELETE" });
      if (!res.ok) throw new Error(String(res.status));
      const remaining = (lists[endpoint] ?? []).filter((i) => (i._id || i.id) !== id);
      lists = { ...lists, [endpoint]: remaining };
      setCachedList(endpoint, remaining);
      toast(`Removed “${item.title}”`, "success");
    } catch {
      toast(`Couldn't delete “${item.title}”. Try again.`, "error");
    }
  }

  // --- Tab + sort -----------------------------------------------------------------------------
  // Both live in the URL (`/?tab=shows&sort=rating`). Going back from a detail page returns to that
  // URL, so you land on the tab you came from (the server renders it directly, no flash of Movies).
  // sessionStorage is only a fallback for a bare "/" (a fresh visit in the same browsing session).
  function sortAllowed(key: string, tab: LibraryTab) {
    if (key === "added" || key === "author") return !!tab.catalog;
    if (key === "runtime") return tab.key === "audiobooks";
    return ["release", "rating", "title"].includes(key);
  }

  const params = $page.url.searchParams;
  let activeTab: LibraryTab = tabByKey(params.get("tab"), tabs) ?? tabs[0];
  let sortOrder: SortKey = sortAllowed(params.get("sort") ?? "", activeTab) ? (params.get("sort") as SortKey) : "release";

  function persist() {
    try {
      sessionStorage.setItem("nt:tab", activeTab.key);
      sessionStorage.setItem("nt:sort", sortOrder);
    } catch { /* storage unavailable */ }
    const url = new URL(location.href);
    url.searchParams.set("tab", activeTab.key);
    if (sortOrder === "release") url.searchParams.delete("sort");
    else url.searchParams.set("sort", sortOrder);
    // replace, not push: switching tabs shouldn't add steps to the browser's back button
    if (url.href !== location.href) goto(url, { replaceState: true, noScroll: true, keepFocus: true });
  }

  let tablist: HTMLDivElement;
  let navTop: HTMLDivElement;
  function revealActiveTab(smooth = false) {
    tick().then(() =>
      tablist?.querySelector('[aria-selected="true"]')?.scrollIntoView({ block: "nearest", inline: "center", behavior: smooth ? "smooth" : "auto" })
    );
  }

  function selectTab(tab: LibraryTab) {
    if (tab === activeTab) return;
    remember();
    activeTab = tab;
    ({ search: libraryFilter, picked } = perTab[tab.key] ?? { search: "", picked: {} });
    if (!sortAllowed(sortOrder, tab)) sortOrder = "release";
    persist();
    revealActiveTab(true);
    // the tab bar sticks to the top while scrolling: when it's stuck, start the new tab at its top
    // instead of somewhere in the middle of it
    if (navTop && navTop.getBoundingClientRect().top < 0) window.scrollTo({ top: navTop.offsetTop });
  }

  onMount(() => {
    if (!$page.url.searchParams.has("tab")) {
      try {
        const tab = tabByKey(sessionStorage.getItem("nt:tab"), tabs);
        const sort = sessionStorage.getItem("nt:sort");
        if (tab) activeTab = tab;
        if (sort && sortAllowed(sort, activeTab)) sortOrder = sort as SortKey;
        if (tab) persist();
      } catch { /* storage unavailable */ }
    }
    try {
      perTab = JSON.parse(sessionStorage.getItem("nt:filters") ?? "{}") ?? {};
    } catch { perTab = {}; }
    ({ search: libraryFilter, picked } = perTab[activeTab.key] ?? { search: "", picked: {} });
    restored = true;
    revealActiveTab();
    // game platform names; only fetched when there is a Games tab
    if (tabs.some((t) => t.key === "games")) return systems.subscribe((s) => (systemList = s));
  });

  // --- Search + filters -----------------------------------------------------------------------
  // Each tab keeps its own, also when you come back from a detail page (sessionStorage).
  let libraryFilter = "";
  let picked: Picked = {};
  let perTab: Record<string, TabFilters> = {};
  let restored = false;
  let filtersOpen = false;
  let systemList: GameSystem[] = [];

  function remember() {
    if (!restored) return;
    perTab = { ...perTab, [activeTab.key]: { search: libraryFilter, picked } };
    try { sessionStorage.setItem("nt:filters", JSON.stringify(perTab)); } catch { /* storage unavailable */ }
  }
  $: libraryFilter, picked, remember();

  function onToggle(e: CustomEvent<{ facet: Facet; value: string }>) {
    picked = toggle(picked, e.detail.facet, e.detail.value);
  }
  function clearFacet(facet: Facet) {
    const { [facet.key]: _, ...rest } = picked;
    picked = rest;
  }
  function clearAll() {
    picked = {};
    libraryFilter = "";
  }

  // --- Items ----------------------------------------------------------------------------------
  // Every word must match somewhere ("nolan 2010", "fantasy sanderson"), accents ignored.
  const fold = (v: unknown) => String(v).normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  function haystack(i: any): string {
    return fold([
      i.title, i.subtitle, i.title_native, i.title_romaji, i.year, i.release_date, i.published_date,
      ...(i.genres ?? []), ...(i.platforms ?? []), ...(i.game_modes ?? []), i.publisher,
      ...(i.authors ?? []), ...(i.narrators ?? []), i.series?.name, i.isbn_13, i.isbn_10, i.asin,
    ].filter((v) => v !== null && v !== undefined && v !== "").join(" \u0001 "));
  }
  function filterEntries(entries: Entry[], filter: string) {
    const words = fold(filter).split(/\s+/).filter(Boolean);
    if (!words.length) return entries;
    return entries.filter(({ item }) => {
      const h = haystack(item);
      return words.every((w) => h.includes(w));
    });
  }

  const byTitle = (a: any, b: any) => (a.title ?? "").localeCompare(b.title ?? "", undefined, { sensitivity: "base", numeric: true });

  function compare(a: any, b: any, order: string) {
    // full date (YYYYMMDD), newest first; same date -> alphabetical
    if (order === "release") return releaseKey(b) - releaseKey(a) || byTitle(a, b);
    // for Books/Audiobooks "Rating" is MY rating; other media keep their public rating (manga: AniList score)
    if (order === "rating") {
      const score = (i: any) => i.personal_rating ?? i.rating ?? i.average_score ?? 0;
      return score(b) - score(a);
    }
    if (order === "title") return byTitle(a, b);
    if (order === "added") return (b.added_at ?? "").localeCompare(a.added_at ?? "");
    if (order === "author") return (a.authors?.[0] ?? "￿").localeCompare(b.authors?.[0] ?? "￿") || byTitle(a, b);
    if (order === "runtime") return (b.runtime_minutes ?? 0) - (a.runtime_minutes ?? 0);
    return 0;
  }

  function entriesFor(tab: LibraryTab, all: typeof lists): Entry[] {
    return tab.sources.flatMap((endpoint) =>
      (all[endpoint] ?? []).filter((item) => belongsTo(tab, endpoint, item, tabs)).map((item) => ({ item, endpoint })));
  }

  function tabStatusOf(tab: LibraryTab, st: typeof status): "loading" | "ok" | "error" {
    const s = tab.sources.map((e) => st[e] ?? "loading");
    if (s.includes("loading")) return "loading";
    return s.every((x) => x === "error") ? "error" : "ok";
  }

  const FILTER_HINT: Record<string, string> = {
    games: "Filter by title, genre, platform, year...",
    comics: "Filter by title, publisher, year...",
    manga: "Filter by title (any script), genre, year...",
    books: "Filter by title, author, series, ISBN...",
    audiobooks: "Filter by title, author, narrator, series...",
  };

  // `sortOrder` / `libraryFilter` / `lists` are passed in explicitly so Svelte tracks them.
  $: entries = entriesFor(activeTab, lists);
  $: sorted = [...entries].sort((a, b) => compare(a.item, b.item, sortOrder));
  $: searched = filterEntries(sorted, libraryFilter);
  $: ctx = { systemLabel: (k: string) => systemList.find((s) => s.key === k)?.label ?? k } satisfies FilterContext;
  $: facets = FACETS[activeTab.key] ?? [];
  $: ({ result: visible, views } = applyFilters(searched, facets, picked, ctx));
  $: activeFilters = views.flatMap((v) => v.options.filter((o) => o.picked).map((o) => ({ facet: v.facet, value: o.value })));
  $: nPicked = pickedCount(picked);
  $: tabStatus = tabStatusOf(activeTab, status);
  $: counts = Object.fromEntries(tabs.map((t) => [t.key, lists[t.sources[0]] ? entriesFor(t, lists).length : null]));
  $: gamesToSort = (lists.games ?? []).filter((g) => !g.played_on?.length).length; // TEMP(game-migration)
  $: mixed = activeTab.sources.length > 1; // Documentaries: say which are films and which are series

  function onItemAdded(e: CustomEvent<{ type: string }>) {
    const map: Record<string, Endpoint> = {
      Movie: "movies", Show: "shows", Anime: "animes", Game: "games", Comic: "comics", Manga: "manga", Book: "books", Audiobook: "audiobooks",
    };
    const endpoint = map[e.detail.type];
    if (endpoint) fetchData(endpoint);
  }
</script>

<svelte:head><title>NerdTracker</title></svelte:head>

<main class="relative bg-gray-900 min-h-screen text-gray-100 overflow-x-clip">

  <!-- Particle background -->
  <ParticleBackground />

  <!-- Header -->
  <header class="relative z-50 px-4 pt-5 pb-4 sm:p-6 text-center">
    <!-- the account menu (profile picture) sits in the top-right corner, from the root layout -->
    <h1 class="text-3xl sm:text-4xl md:text-5xl font-bold mb-3 sm:mb-4 text-blue-400">NerdTracker</h1>
    <SearchBar on:itemAdded={onItemAdded} />
  </header>

  <!-- Tabs: stick to the top while scrolling, scroll sideways on narrow screens -->
  <div bind:this={navTop} aria-hidden="true"></div>
  <nav aria-label="Library sections" class="sticky top-0 z-40 mb-4 sm:mb-6 border-b border-gray-700 bg-gray-900/85 backdrop-blur-md">
    <div
      bind:this={tablist}
      role="tablist"
      class="flex gap-x-1 sm:gap-x-4 overflow-x-auto px-2 lg:justify-center [scrollbar-width:none] [&::-webkit-scrollbar]:hidden
        [mask-image:linear-gradient(to_right,transparent,black_12px,black_calc(100%-12px),transparent)] lg:[mask-image:none]"
    >
      {#each tabs as t (t.key)}
        {@const selected = activeTab === t}
        <button
          type="button"
          role="tab"
          aria-selected={selected}
          class="relative shrink-0 py-3 px-3 sm:px-4 font-semibold transition-colors {selected ? 'text-white' : 'text-gray-400 hover:text-white'}"
          on:click={() => selectTab(t)}
        >
          {t.label}
          {#if counts[t.key]}
            <span class="ml-1 rounded-full px-1.5 py-px text-xs font-medium tabular-nums {selected ? 'bg-blue-500/30 text-blue-100' : 'bg-gray-800 text-gray-400'}">{counts[t.key]}</span>
          {/if}
          {#if selected}
            <span class="absolute bottom-0 left-2 right-2 h-1 bg-blue-500 rounded-full"></span>
          {/if}
        </button>
      {/each}
    </div>
  </nav>

  <div class="relative z-10 flex flex-wrap items-center gap-x-3 gap-y-2 mb-4 px-3 sm:px-4 md:px-6">
    {#if entries.length}
      <input
        type="search"
        bind:value={libraryFilter}
        aria-label="Filter your {activeTab.noun}"
        placeholder={FILTER_HINT[activeTab.key] ?? "Filter by title, genre, year..."}
        enterkeyhint="search"
        class="order-first basis-full sm:basis-auto flex-1 sm:min-w-48 sm:max-w-md bg-gray-800 border border-gray-700 text-gray-100 placeholder-gray-500 rounded-lg px-3 py-2 sm:py-1 focus:outline-none focus:ring-2 focus:ring-blue-400"
      />
      <button
        type="button"
        aria-expanded={filtersOpen}
        aria-controls="library-filters"
        on:click={() => (filtersOpen = !filtersOpen)}
        class="inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 sm:py-1 text-sm font-medium transition-colors
          {filtersOpen || nPicked ? 'border-blue-400 bg-blue-500/20 text-blue-50' : 'border-gray-700 bg-gray-800 text-gray-200 hover:bg-gray-700'}"
      >
        <svg aria-hidden="true" viewBox="0 0 20 20" fill="currentColor" class="h-4 w-4"><path d="M3 4.5A1.5 1.5 0 0 1 4.5 3h11A1.5 1.5 0 0 1 17 4.5v1.38a1.5 1.5 0 0 1-.44 1.06L12 11.5v4.38a1 1 0 0 1-.55.9l-2 1A1 1 0 0 1 8 16.88V11.5L3.44 6.94A1.5 1.5 0 0 1 3 5.88V4.5Z"/></svg>
        Filters
        {#if nPicked}<span class="rounded-full bg-blue-500 px-1.5 text-xs tabular-nums text-white">{nPicked}</span>{/if}
        <svg aria-hidden="true" viewBox="0 0 20 20" fill="currentColor" class="h-4 w-4 transition-transform {filtersOpen ? 'rotate-180' : ''}"><path fill-rule="evenodd" d="M5.22 8.22a.75.75 0 0 1 1.06 0L10 11.94l3.72-3.72a.75.75 0 1 1 1.06 1.06l-4.25 4.25a.75.75 0 0 1-1.06 0L5.22 9.28a.75.75 0 0 1 0-1.06Z" clip-rule="evenodd"/></svg>
      </button>
    {/if}
    <p class="text-sm text-gray-400 mr-auto" aria-live="polite">
      {#if entries.length}{visible.length}{visible.length !== entries.length ? ` of ${entries.length}` : ""} {activeTab.noun}{/if}
    </p>
    <div class="flex items-center gap-2">
      <label for="sort" class="text-sm text-gray-400">Sort</label>
      <select id="sort" bind:value={sortOrder} on:change={persist} class="bg-gray-800 border border-gray-700 text-gray-100 rounded-lg px-2 py-1.5 sm:py-1 text-sm">
        <option value="release">Release Date</option>
        <option value="rating">{activeTab.catalog ? "My Rating" : "Rating"}</option>
        <option value="title">Title</option>
        {#if activeTab.catalog}
          <option value="author">Author</option>
          <option value="added">Recently Added</option>
        {/if}
        {#if activeTab.key === "audiobooks"}<option value="runtime">Runtime</option>{/if}
      </select>
    </div>
  </div>

  {#if entries.length && (filtersOpen || activeFilters.length)}
    <div class="relative z-10 mb-4 space-y-3 px-3 sm:px-4 md:px-6">
      {#if filtersOpen}
        <FilterPanel {views} on:toggle={onToggle} on:clear={(e) => clearFacet(e.detail.facet)} />
      {/if}
      {#if activeFilters.length}
        <div class="flex flex-wrap items-center gap-1.5" aria-label="Active filters">
          {#each activeFilters as f (f.facet.key + f.value)}
            <button
              type="button"
              on:click={() => (picked = toggle(picked, f.facet, f.value))}
              aria-label="Remove filter {f.facet.label}: {f.value}"
              class="inline-flex items-center gap-1.5 rounded-full bg-blue-500/20 border border-blue-500/50 pl-2.5 pr-2 py-0.5 text-sm text-blue-50 hover:bg-blue-500/35"
            >
              <span class="text-blue-300/80">{f.facet.label}:</span> {f.value}
              <span aria-hidden="true" class="text-blue-200">×</span>
            </button>
          {/each}
          <button type="button" class="ml-1 text-sm text-gray-400 hover:text-white hover:underline" on:click={() => (picked = {})}>Clear all</button>
        </div>
      {/if}
    </div>
  {/if}

  <!-- TEMP(game-migration) -->
  {#if activeTab.key === "games" && gamesToSort}
    <a href="/game-migration" class="relative z-10 mx-3 mb-4 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-blue-500/40 bg-blue-950/70 px-4 py-3 text-sm hover:bg-blue-900/70 sm:mx-4 md:mx-6">
      <span>{gamesToSort} {gamesToSort === 1 ? "game doesn't" : "games don't"} say where you played {gamesToSort === 1 ? "it" : "them"} yet.</span>
      <span class="font-semibold text-blue-300">Sort them out →</span>
    </a>
  {/if}

  <!-- Grid section -->
  <section
    aria-label={activeTab.label}
    class="relative z-10 grid grid-cols-2 min-[540px]:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 xl:grid-cols-6 2xl:grid-cols-7 gap-3 sm:gap-6 px-3 sm:px-4 md:px-6 pb-12"
  >
    {#if entries.length === 0 && tabStatus === "error"}
      <p class="col-span-full text-center text-gray-400 py-10" role="alert">
        Couldn't load your {activeTab.noun}. Check that the server is reachable, then refresh the page.
      </p>
    {:else if entries.length === 0 && tabStatus === "loading"}
      {#each Array(8) as _}
        <div class="aspect-[2/3] rounded-xl bg-gray-800/70 animate-pulse motion-reduce:animate-none" aria-hidden="true"></div>
      {/each}
    {:else if entries.length === 0}
      <p class="col-span-full text-center text-gray-400 py-10">
        {#if activeTab.key === "documentaries"}
          No documentaries yet. Movies and shows that TMDb lists under the Documentary genre show up here.
        {:else}
          No {activeTab.noun} yet. Search for {activeTab.catalog ? "a title, author or ISBN" : "a title"} above to add {activeTab.catalog ? "one you've finished" : "your first"}.
        {/if}
      </p>
    {:else if visible.length === 0}
      <p class="col-span-full text-center text-gray-400 py-10">
        No {activeTab.noun} match {libraryFilter.trim() ? `“${libraryFilter.trim()}”` : ""}{libraryFilter.trim() && nPicked ? " with " : ""}{nPicked ? (nPicked === 1 ? "this filter" : "these filters") : ""}.
        <button type="button" class="text-blue-400 hover:underline" on:click={clearAll}>Clear {libraryFilter.trim() && nPicked ? "search and filters" : nPicked ? "filters" : "search"}</button>
      </p>
    {:else}
      {#each visible as { item, endpoint } (`${endpoint}:${item._id}`)}
        {#if endpoint === "books" || endpoint === "audiobooks"}
          <CatalogCard {item} kind={endpoint === "books" ? "book" : "audiobook"} on:delete={() => deleteItem(item, endpoint)} />
        {:else}
          <MediaCard
            {item}
            kind={endpoint}
            badge={mixed ? (endpoint === "movies" ? "Film" : "Series") : ""}
            on:delete={() => deleteItem(item, endpoint)}
          />
        {/if}
      {/each}
    {/if}
  </section>

</main>
