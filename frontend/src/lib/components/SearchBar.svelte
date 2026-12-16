<script lang="ts">
  import { createEventDispatcher, tick } from "svelte";
  import { apiFetch, errorMessage, getCachedList } from "$lib/api";
  import { me } from "$lib/auth";
  import { LIBRARY, belongsTo, endpointsFor, isDocumentary, visibleTabs, type Endpoint } from "$lib/library";
  import { toast } from "$lib/toast";
  import GameSystemsDialog from "$lib/components/GameSystemsDialog.svelte";
  import { tmdb, onImgError } from "$lib/img";
  import { ASIN_LIKE, ISBN_LIKE, formatRuntime, peopleLine } from "$lib/media";
  const dispatch = createEventDispatcher();

  let query = "";
  let results: any[] = [];
  let loading = false;
  let open = true; // dropdown visibility (Esc / click outside hide it without losing the results)
  let adding = false; // blocks double-adds while a request is in flight
  let searchedQuery = ""; // the query the current results belong to
  let searchFailed = false;
  let root: HTMLDivElement;
  let listEl: HTMLUListElement;

  let highlightedIndex = -1; // for keyboard navigation
  let inputEl: HTMLInputElement;

  // --- Debounce and Cancellation state ---
  let debounceTimeout: ReturnType<typeof setTimeout> | null = null;
  let currentController: AbortController | null = null;

  // --- In-memory cache with expiry ---
  const cache = new Map<string, { timestamp: number; data: any[] }>();
  const CACHE_TTL = 120_000; // 2 minutes

  const SEARCH_SOURCES = [
    { type: "Movie", path: "tmdb/search/movie" },
    { type: "Show", path: "tmdb/search/tv" },
    { type: "Anime", path: "tmdb/search/anime" },
    { type: "Game", path: "igdb/search/game" },
    { type: "Comic", path: "comics/search" },
    { type: "Manga", path: "manga/search" },
    { type: "Book", path: "books/search" },
    { type: "Audiobook", path: "audiobooks/search" }
  ];

  const CATALOG_TYPES = ["Book", "Audiobook"];
  // these land in the Documentaries tab
  const isDocResult = (item: any) => (item.type === "Movie" || item.type === "Show") && isDocumentary(item);
  const isCatalog = (type: string) => CATALOG_TYPES.includes(type);

  // An ISBN (or, for audiobooks, an ASIN) can only mean a book / audiobook: skip the other sources.
  function sourcesFor(q: string) {
    const compact = q.trim();
    if (ISBN_LIKE.test(compact)) return sources.filter(s => isCatalog(s.type));
    if (ASIN_LIKE.test(compact)) return sources.filter(s => s.type === "Audiobook");
    return sources;
  }

  // providers that failed / timed out during the last search (shown quietly under the results)
  let providerIssues: string[] = [];

  const ENDPOINT_FOR_TYPE: Record<string, Endpoint> = {
    Movie: "movies", Show: "shows", Anime: "animes", Game: "games", Comic: "comics", Manga: "manga",
    Book: "books", Audiobook: "audiobooks"
  };
  // Only search for what this user has a tab for (Settings > Library tabs).
  $: tabs = visibleTabs($me?.hidden_tabs);
  $: endpoints = endpointsFor(tabs);
  $: sources = SEARCH_SOURCES.filter((s) => endpoints.includes(ENDPOINT_FOR_TYPE[s.type]));
  // e.g. Movies off but Documentaries on: movies are searched, but only documentaries are offered
  const hasTab = (item: any) => tabs.some((t) => belongsTo(t, ENDPOINT_FOR_TYPE[item.type], item, tabs));
  $: placeholder = tabs.length === LIBRARY.length
    ? "Search to add movies, games, books…"
    : `Search to add ${tabs.slice(0, 3).map((t) => t.noun).join(", ")}${tabs.length > 3 ? "…" : ""}`;

  // which stored field holds the external (search) id for each type
  const ID_FIELD_FOR_TYPE: Record<string, string> = {
    Movie: "tmdb_id", Show: "tmdb_id", Anime: "tmdb_id", Game: "igdb_id", Comic: "comicvine_id", Manga: "anilist_id"
  };

  async function searchAllInternal(q: string) {
    if (q.length < 2) {
      if (currentController) currentController.abort();
      loading = false;
      results = [];
      searchedQuery = "";
      highlightedIndex = -1;
      return;
    }

    const cached = cache.get(q);
    if (cached && Date.now() - cached.timestamp < CACHE_TTL) {
      results = cached.data;
      searchedQuery = q;
      searchFailed = false;
      highlightedIndex = -1;
      return;
    }

    loading = true;

    // Cancel previous request if still running
    if (currentController) {
      currentController.abort();
    }
    const controller = new AbortController();
    currentController = controller;
    const { signal } = controller;

    const collected: any[] = [];
    const issues = new Set<string>();
    providerIssues = [];
    searchFailed = false;
    let allOk = true;

    // Each source reports as soon as it answers, so fast ones show up immediately instead of
    // everything waiting for the slowest (ComicVine, TV detail lookups). A source that fails no
    // longer throws away the results of the others.
    await Promise.all(
      sourcesFor(q).map(async ({ type, path }) => {
        try {
          const res = await apiFetch(`/${path}?query=${encodeURIComponent(q)}`, { signal });
          const body = res.ok ? await res.json() : null;
          // Books/Audiobooks answer { results, providers }; the older sources answer a plain list
          const data = Array.isArray(body) ? body : body?.results;
          if (!Array.isArray(data)) { allOk = false; return; }
          if (!Array.isArray(body) && body?.providers) {
            for (const [name, st] of Object.entries<any>(body.providers)) {
              if (st.status === "error" || st.status === "timeout") issues.add(name.replace(/_/g, " "));
            }
            providerIssues = [...issues];
          }
          if (signal.aborted) return;
          collected.push(...data.map((item: any) => ({ ...item, type })).filter(hasTab));
          results = [...collected].sort((a, b) => (b.popularity ?? 0) - (a.popularity ?? 0));
          highlightedIndex = -1;
        } catch (err: any) {
          allOk = false;
          if (err.name !== "AbortError") console.error(`Search failed (${type}):`, err);
        }
      })
    );

    if (signal.aborted) return; // superseded by a newer query
    if (allOk) cache.set(q, { timestamp: Date.now(), data: results });
    searchFailed = !allOk && collected.length === 0;
    searchedQuery = q;
    loading = false;
  }

  function searchAll() {
    open = true;
    if (debounceTimeout) clearTimeout(debounceTimeout);
    debounceTimeout = setTimeout(() => {
      searchAllInternal(query);
    }, 300); // 300ms debounce
  }

  // A game first asks where it was played; the dialog's Save does the adding.
  let gameToAdd: any = null;
  async function addGame(game: any, playedOn: string[]) {
    const params = new URLSearchParams({ igdb_id: String(game.id) });
    playedOn.forEach((key) => params.append("played_on", key));
    const res = await apiFetch(`/games/?${params}`, { method: "POST" });
    if (!res.ok) throw new Error(await errorMessage(res, `Couldn't add “${game.title}”. Try again.`));
    gameToAdd = null;
    added(game);
  }

  function added(item: any) {
    toast(`Added “${item.title}” to your library`, "success");
    query = "";
    results = [];
    highlightedIndex = -1;
    // the home page re-fetches just this list (and refreshes its cache)
    dispatch('itemAdded', { type: item.type });
  }

  async function addItem(item: any) {
    const endpoint = ENDPOINT_FOR_TYPE[item.type];
    if (!endpoint || adding) return;

    // check the library the home page already loaded (per type) before sending a request
    const idField = ID_FIELD_FOR_TYPE[item.type];
    const library = getCachedList(endpoint);
    const alreadyThere = isCatalog(item.type)
      ? library?.some((e) =>
          (item.identifiers?.isbn_13 && e.isbn_13 === item.identifiers.isbn_13) ||
          (item.identifiers?.asin && e.asin === item.identifiers.asin))
      : library?.some((existing) => (item.ids ?? [item.id]).includes(existing[idField]));
    if (alreadyThere) {
      toast(`“${item.title}” is already in your library`, "info");
      return;
    }

    if (item.type === "Game") {
      gameToAdd = item;
      return;
    }

    adding = true;
    try {
      let res;

      if (isCatalog(item.type)) {
        // The server re-fetches and merges the metadata from these identifiers itself.
        res = await apiFetch(`/${endpoint}/`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ identifiers: item.identifiers })
        });
        if (res.status === 409) {
          toast(`“${item.title}” is already in your library`, "info");
          return;
        }
      } else if (item.type === "Comic") {
        res = await apiFetch(`/comics/?comicvine_id=${item.id}`, { method: "POST" });
      } else if (item.type === "Manga") {
        res = await apiFetch(`/manga/?anilist_id=${item.id}`, { method: "POST" });
      } else {
        // Movies, Shows, Anime
        res = await apiFetch(`/${endpoint}/?tmdb_id=${item.id}`, { method: "POST" });
      }

      if (!res.ok) {
        const errText = await res.text();
        console.error("Error adding item:", errText);
        let reason = "";
        if (isCatalog(item.type)) {
          try { const d = JSON.parse(errText).detail; reason = typeof d === "string" ? ` ${d}` : ""; } catch { /* not JSON */ }
        }
        toast(`Couldn't add “${item.title}”.${reason}`, "error");
        return;
      }

      added(item);
    } catch (err) {
      console.error("Add failed:", err);
      toast(`Couldn't add “${item.title}”. Check your connection and try again.`, "error");
    } finally {
      adding = false;
    }
  }

  function handleKeydown(e: KeyboardEvent) {
    if (!results.length) return;
    if (!open && (e.key === "ArrowDown" || e.key === "ArrowUp")) open = true;

    if (e.key === "ArrowDown") {
      highlightedIndex = (highlightedIndex + 1) % results.length;
      e.preventDefault();
      keepHighlightVisible();
    }
    if (e.key === "ArrowUp") {
      highlightedIndex = (highlightedIndex - 1 + results.length) % results.length;
      e.preventDefault();
      keepHighlightVisible();
    }
    if (e.key === "Enter") {
      if (highlightedIndex >= 0) addItem(results[highlightedIndex]);
      e.preventDefault();
    }
    if (e.key === "Escape") {
      open = false;
      highlightedIndex = -1;
    }
  }

  // arrow-key navigation scrolls the highlighted row into view inside the dropdown
  function keepHighlightVisible() {
    tick().then(() => listEl?.querySelector('[data-active="true"]')?.scrollIntoView({ block: "nearest" }));
  }

  function onWindowClick(e: MouseEvent) {
    if (root && !root.contains(e.target as Node)) open = false;
  }

  const TYPE_ICON: Record<string, string> = {
    Movie: "🎬", Show: "📺", Anime: "🍥", Game: "🎮", Comic: "💥", Manga: "📕", Book: "📖", Audiobook: "🎧"
  };
</script>

<svelte:window on:click={onWindowClick} />

{#if gameToAdd}
  <GameSystemsDialog
    igdbId={gameToAdd.id}
    title={gameToAdd.title}
    year={gameToAdd.year}
    cover={gameToAdd.poster}
    suggested={gameToAdd.systems}
    action="Add to library"
    save={(systems) => addGame(gameToAdd, systems)}
    on:close={() => (gameToAdd = null)}
  />
{/if}

<div bind:this={root} class="relative w-full max-w-md mx-auto z-50">
  <input
    bind:this={inputEl}
    type="search"
    enterkeyhint="search"
    bind:value={query}
    on:input={searchAll}
    on:keydown={handleKeydown}
    on:focus={() => (open = true)}
    aria-label="Search to add to your library"
    autocomplete="off"
    spellcheck="false"
    {placeholder}
    class="w-full border border-gray-700 rounded-lg px-3 py-2.5 sm:p-2 bg-gray-800 text-gray-100 placeholder-gray-500 focus:outline-none focus:ring-2 focus:ring-blue-400"
  />

  {#if open && loading && results.length === 0}
    <div class="absolute bg-gray-800 border border-gray-700 rounded-lg shadow-lg w-full mt-1 p-3 text-left text-gray-400 z-50" role="status">Searching…</div>
  {:else if open && !loading && query.length >= 2 && results.length === 0 && searchedQuery === query}
    <div class="absolute bg-gray-800 border border-gray-700 rounded-lg shadow-lg w-full mt-1 p-3 text-left text-gray-400 z-50" role="status">
      {searchFailed ? "Search is unavailable right now. Try again in a moment." : `No results for “${query}”.`}
    </div>
  {/if}

  {#if open && results.length > 0}
  <ul bind:this={listEl} class="absolute bg-gray-800 border border-gray-700 w-full mt-1 rounded-lg shadow-lg z-50 max-h-[60vh] sm:max-h-96 overflow-y-auto overscroll-contain text-left">
    {#each results as item, i}
      <li>
        <button
          type="button"
          data-active={i === highlightedIndex}
          disabled={adding}
          class="flex items-center gap-3 w-full text-left p-2 cursor-pointer rounded disabled:opacity-60 disabled:cursor-wait
            {i === highlightedIndex ? 'bg-gray-700' : ''} hover:bg-gray-700"
          on:click={() => addItem(item)}
        >
          {#if item.poster}
            <img src={tmdb(item.poster, "w92")} on:error={(e) => onImgError(e, item.poster)} alt="" width="40" height="56" loading="lazy" decoding="async" class="w-10 h-14 shrink-0 object-cover rounded bg-gray-700" />
          {:else}
            <div class="w-10 h-14 shrink-0 rounded bg-gray-700 flex items-center justify-center" aria-hidden="true">{TYPE_ICON[item.type] ?? "📁"}</div>
          {/if}

          <div class="min-w-0">
            <span class="block font-medium text-gray-100 leading-snug">{item.title}</span>

            <span class="text-sm text-gray-400">
              {item.type}{isDocResult(item) ? " · Documentary" : ""}{item.year ? ` · ${item.year}` : ""}
            </span>

            {#if isCatalog(item.type)}
              <div class="text-xs text-gray-400">
                {[
                  peopleLine(item.authors, 2),
                  item.type === 'Audiobook' && item.narrators?.length ? `🎙️ ${peopleLine(item.narrators, 1)}` : '',
                  item.type === 'Audiobook' ? formatRuntime(item.runtime_minutes) : '',
                  item.type === 'Book' && item.page_count ? `${item.page_count} pages` : '',
                  item.type === 'Audiobook' && item.recording_type ? item.recording_type : '',
                ].filter(Boolean).join(' • ')}
              </div>
              {#if item.publisher || item.identifiers?.isbn_13 || item.identifiers?.asin}
                <div class="text-xs text-gray-500">
                  {[item.publisher, item.identifiers?.isbn_13 ? `ISBN ${item.identifiers.isbn_13}` : item.identifiers?.asin ? `ASIN ${item.identifiers.asin}` : ''].filter(Boolean).join(' • ')}
                </div>
              {/if}
            {/if}

            {#if item.type === 'Comic'}
              <div class="text-xs text-gray-400">
                {item.count_of_issues ? `${item.count_of_issues} issues` : ""}
                {item.publisher ? ` • ${item.publisher}` : ""}
              </div>
            {/if}
          </div>
        </button>
      </li>
    {/each}
    {#if providerIssues.length}
      <li class="p-2 text-xs text-amber-300 border-t border-gray-700" aria-live="polite">
        ⚠️ Some results may be missing: {providerIssues.join(", ")} unavailable
      </li>
    {/if}
  </ul>
{/if}

</div>
