<script lang="ts">
  import { onMount, tick } from "svelte";
  import { browser } from "$app/environment";
  import SearchBar from "$lib/components/SearchBar.svelte";
  import ParticleBackground from "$lib/components/ParticleBackground.svelte";
  import MediaCard from "$lib/components/MediaCard.svelte";
  import CatalogCard from "$lib/components/CatalogCard.svelte";
  import { API_BASE, fetchList, getCachedList, setCachedList } from "$lib/api";
  import { itemYear } from "$lib/media";
  import { toast } from "$lib/toast";

  // One entry per library tab. `endpoint` is also the detail-page route.
  const LIBRARY = [
    { label: "Movies", endpoint: "movies", type: "Movie", noun: "movies" },
    { label: "Shows", endpoint: "shows", type: "Show", noun: "shows" },
    { label: "Anime", endpoint: "animes", type: "Anime", noun: "anime" },
    { label: "Games", endpoint: "games", type: "Game", noun: "games" },
    { label: "Comics", endpoint: "comics", type: "Comic", noun: "comics" },
    { label: "Manga", endpoint: "manga", type: "Manga", noun: "manga" },
    { label: "Books", endpoint: "books", type: "Book", noun: "books" },
    { label: "Audiobooks", endpoint: "audiobooks", type: "Audiobook", noun: "audiobooks" },
  ] as const;

  let lists: Record<string, any[]> = {};
  let status: Record<string, "loading" | "ok" | "error"> = {};
  let activeTab: string = "Movies";

  // Show the last-known list instantly when we have one (e.g. coming back from a detail page),
  // then refresh it in the background.
  async function fetchData(endpoint: string) {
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
  // and their results were thrown away.
  if (browser) LIBRARY.forEach((l) => fetchData(l.endpoint));

  async function deleteItem(item: any, endpoint: string) {
    const id = item._id || item.id;
    if (!id) return toast("Couldn't delete: this item has no ID.", "error");
    if (!confirm(`Remove "${item.title}" from your library?`)) return;
    try {
      const res = await fetch(`${API_BASE}/${endpoint}/${id}`, { method: "DELETE" });
      if (!res.ok) throw new Error(String(res.status));
      const remaining = (lists[endpoint] ?? []).filter((i) => (i._id || i.id) !== id);
      lists = { ...lists, [endpoint]: remaining };
      setCachedList(endpoint, remaining);
      toast(`Removed “${item.title}”`, "success");
    } catch {
      toast(`Couldn't delete “${item.title}”. Try again.`, "error");
    }
  }

  let sortOrder: "release" | "rating" | "title" | "added" | "author" | "runtime" = "release"; // default sorting

  // Books / Audiobooks have a few extra sort keys and a text filter; the other tabs behave exactly as before.
  // (Deliberately no `$:` statements that assign sortOrder: in this legacy-syntax component they stop the
  // template from re-sorting. The fallback happens in the tab click handler instead.)
  const isCatalog = (tab: string) => tab === "Books" || tab === "Audiobooks";
  function sortAllowed(key: string, tab: string) {
    if (key === "added" || key === "author") return isCatalog(tab);
    if (key === "runtime") return tab === "Audiobooks";
    return true;
  }

  // Remember the tab + sort for this browsing session, so "back" from a detail page lands where you were.
  function persist() {
    try {
      sessionStorage.setItem("nt:tab", activeTab);
      sessionStorage.setItem("nt:sort", sortOrder);
    } catch { /* storage unavailable */ }
  }
  function revealActiveTab() {
    tick().then(() =>
      document.querySelector('[role="tab"][aria-selected="true"]')?.scrollIntoView({ block: "nearest", inline: "center" })
    );
  }
  function selectTab(tab: string) {
    activeTab = tab;
    if (!sortAllowed(sortOrder, tab)) sortOrder = "release";
    persist();
    revealActiveTab();
  }
  onMount(() => {
    try {
      const tab = sessionStorage.getItem("nt:tab");
      const sort = sessionStorage.getItem("nt:sort");
      if (tab && LIBRARY.some((l) => l.label === tab)) activeTab = tab;
      if (sort && sortAllowed(sort, activeTab)) sortOrder = sort as typeof sortOrder;
    } catch { /* storage unavailable */ }
    revealActiveTab();
  });

  let libraryFilter = "";
  function filterCatalog(items: any[], filter: string) {
    const q = filter.trim().toLowerCase();
    if (!q) return items;
    return items.filter(i =>
      [i.title, i.subtitle, ...(i.authors ?? []), ...(i.narrators ?? []), i.series?.name, i.isbn_13, i.isbn_10, i.asin, ...(i.genres ?? [])]
        .some(v => v && String(v).toLowerCase().includes(q)));
  }

  const byTitle = (a: any, b: any) => a.title.localeCompare(b.title, undefined, { sensitivity: "base", numeric: true });

  function sortItems(items: any[], order: string) {
    return [...items].sort((a, b) => {
      if (order === "release") return itemYear(b) - itemYear(a);
      // for Books/Audiobooks "Rating" is MY rating; other media keep their public rating (manga: AniList score)
      if (order === "rating") {
        const score = (i: any) => i.personal_rating ?? i.rating ?? i.average_score ?? 0;
        return score(b) - score(a);
      }
      if (order === "title") return byTitle(a, b);
      if (order === "added") return (b.added_at ?? "").localeCompare(a.added_at ?? "");
      if (order === "author") return (a.authors?.[0] ?? "\uffff").localeCompare(b.authors?.[0] ?? "\uffff") || byTitle(a, b);
      if (order === "runtime") return (b.runtime_minutes ?? 0) - (a.runtime_minutes ?? 0);
      return 0;
    });
  }

  // `sortOrder` / `libraryFilter` are passed in explicitly so Svelte tracks them.
  $: tab = LIBRARY.find((l) => l.label === activeTab) ?? LIBRARY[0];
  $: items = lists[tab.endpoint] ?? [];
  $: sorted = sortItems(items, sortOrder);
  $: visible = isCatalog(activeTab) ? filterCatalog(sorted, libraryFilter) : sorted;
  $: tabStatus = status[tab.endpoint] ?? "loading";

  function onItemAdded(e: CustomEvent<{ type: string }>) {
    const l = LIBRARY.find((x) => x.type === e.detail.type);
    if (l) fetchData(l.endpoint);
  }
</script>

<svelte:head><title>NerdTracker</title></svelte:head>

<main class="relative bg-gray-900 min-h-screen text-gray-100 overflow-x-hidden">

  <!-- Particle background -->
  <ParticleBackground />

  <!-- Header -->
  <header class="relative z-50 p-6 text-center">
    <h1 class="text-4xl md:text-5xl font-bold mb-4 text-blue-400">NerdTracker</h1>
    <SearchBar on:itemAdded={onItemAdded} />
  </header>

  <!-- Tabs (scroll sideways on narrow screens) -->
  <nav aria-label="Library sections" class="relative z-10 mb-6 border-b border-gray-700">
    <div role="tablist" class="flex gap-x-2 sm:gap-x-6 overflow-x-auto px-2 sm:justify-center [scrollbar-width:none]">
      {#each LIBRARY as l (l.label)}
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === l.label}
          class="relative shrink-0 py-2 px-4 font-semibold transition-colors {activeTab === l.label ? 'text-white' : 'text-gray-400 hover:text-white'}"
          on:click={() => selectTab(l.label)}
        >
          {l.label}
          {#if activeTab === l.label}
            <span class="absolute bottom-0 left-0 w-full h-1 bg-blue-500 rounded-full"></span>
          {/if}
        </button>
      {/each}
    </div>
  </nav>

  <div class="relative z-10 flex flex-wrap justify-end items-center gap-x-4 gap-y-2 mb-4 px-4 md:px-6">
    {#if isCatalog(activeTab)}
      <input
        type="search"
        bind:value={libraryFilter}
        aria-label="Filter your library"
        placeholder="Filter by title, author, {activeTab === 'Audiobooks' ? 'narrator, ' : ''}series, ISBN..."
        class="flex-1 min-w-48 max-w-md bg-gray-800 border border-gray-700 text-gray-100 placeholder-gray-500 rounded px-3 py-1 focus:outline-none focus:ring-2 focus:ring-blue-400"
      />
    {/if}
    <label for="sort" class="text-gray-300">Sort by</label>
    <select id="sort" bind:value={sortOrder} on:change={persist} class="bg-gray-800 border border-gray-700 text-gray-100 rounded px-2 py-1">
      <option value="release">Release Date</option>
      <option value="rating">{isCatalog(activeTab) ? "My Rating" : "Rating"}</option>
      <option value="title">Title</option>
      {#if isCatalog(activeTab)}
        <option value="author">Author</option>
        <option value="added">Recently Added</option>
      {/if}
      {#if activeTab === "Audiobooks"}<option value="runtime">Runtime</option>{/if}
    </select>
  </div>

  <!-- Grid section -->
  <section
    aria-label={tab.label}
    class="relative z-10 grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 xl:grid-cols-6 2xl:grid-cols-7 gap-4 sm:gap-6 px-4 md:px-6 pb-12"
  >
    {#if items.length === 0 && tabStatus === "error"}
      <p class="col-span-full text-center text-gray-400 py-10" role="alert">
        Couldn't load your {tab.noun}. Check that the server is reachable, then refresh the page.
      </p>
    {:else if items.length === 0 && tabStatus === "loading"}
      {#each Array(8) as _}
        <div class="aspect-[2/3] rounded-xl bg-gray-800/70 animate-pulse motion-reduce:animate-none" aria-hidden="true"></div>
      {/each}
    {:else if items.length === 0}
      <p class="col-span-full text-center text-gray-400 py-10">
        No {tab.noun} yet. Search for {isCatalog(activeTab) ? "a title, author or ISBN" : "a title"} above to add {isCatalog(activeTab) ? "one you've finished" : "your first"}.
      </p>
    {:else if visible.length === 0}
      <p class="col-span-full text-center text-gray-400 py-10">No {tab.noun} match your filter.</p>
    {:else}
      {#each visible as item (item._id)}
        {#if isCatalog(activeTab)}
          <CatalogCard {item} kind={tab.endpoint === "books" ? "book" : "audiobook"} on:delete={() => deleteItem(item, tab.endpoint)} />
        {:else}
          <MediaCard {item} kind={tab.endpoint as "movies"} on:delete={() => deleteItem(item, tab.endpoint)} />
        {/if}
      {/each}
    {/if}
  </section>
</main>
