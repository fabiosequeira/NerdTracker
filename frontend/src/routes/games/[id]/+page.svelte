<script lang="ts">
  import ParticleBackground from "$lib/components/ParticleBackground.svelte";
  import Tabs from "$lib/components/Tabs.svelte";
  import DetailMissing from "$lib/components/DetailMissing.svelte";
  import BackButton from "$lib/components/BackButton.svelte";
  import Lightbox from "$lib/components/Lightbox.svelte";
  import GameSystemsDialog from "$lib/components/GameSystemsDialog.svelte";
  import { apiFetch, errorMessage } from "$lib/api";
  import { systems, systemLabels } from "$lib/games";
  import { igdb, onImgError } from "$lib/img";
  import { toast } from "$lib/toast";
  import { formatDate, formatScore, listOrDash, pageTitle, ratingLine } from "$lib/media";

  export let data: any;
  $: game = data.item;
  let activeTab = "Details";

  let editingSystems = false;
  async function saveSystems(played_on: string[]) {
    const res = await apiFetch(`/games/${game._id}`, {
      method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ played_on }),
    });
    if (!res.ok) throw new Error(await errorMessage(res, "Couldn't save. Try again."));
    data = { ...data, item: await res.json() };
    editingSystems = false;
    toast("Saved", "success");
  }

  let showLightbox = false;
  let currentIndex = 0;
  let lightboxImages: string[] = [];
  const openLightbox = (images: string[], i: number) => { lightboxImages = images; currentIndex = i; showLightbox = true; };
  const closeLightbox = () => (showLightbox = false);

  $: extras = [
    ["DLCs", game?.dlcs], ["Expansions", game?.expansions], ["Remakes", game?.remakes],
    ["Remasters", game?.remasters], ["Bundles", game?.bundles]
  ].filter(([, list]) => list?.length) as [string, string[]][];

</script>

<!-- Particle background -->
  <ParticleBackground />

<svelte:head><title>{game ? pageTitle(game.title, game.year) : "Not found · NerdTracker"}</title></svelte:head>

{#if game}
<main class="min-h-screen bg-gray-900 text-gray-100">

  <!-- Hero/Backdrop -->
  <div class="relative w-full h-52 sm:h-64 md:h-80 lg:h-96 z-10">
    {#if game.screenshots?.length || game.artworks?.length}
      <div
        class="absolute inset-0 bg-cover bg-center before:content-[''] before:absolute before:inset-0 before:bg-gradient-to-t before:from-gray-900 before:via-transparent"
        style="background-image: url('{game.screenshots?.[0] ?? game.artworks?.[0]}');"
      ></div>
    {:else}
      <div class="absolute inset-0 bg-gradient-to-br from-gray-800 to-gray-900"></div>
    {/if}

    <!-- Back Arrow -->
    <BackButton endpoint="games" item={game} />

    <!-- Cover -->
    {#if game.cover}
      <img
        src={igdb(game.cover, "t_cover_big")}
        on:error={(e) => onImgError(e, game.cover)}
        decoding="async"
        fetchpriority="high"
        alt={game.title}
        class="absolute left-4 sm:left-6 bottom-[-3rem] sm:bottom-[-4rem] md:bottom-[-6rem] w-28 sm:w-44 md:w-56 rounded-lg shadow-2xl border-2 sm:border-4 border-gray-900 z-20"
      />
    {/if}
    {#if game.cover}
      <div class="absolute left-36 right-4 bottom-[-2.75rem] z-20 sm:hidden" aria-hidden="true">
        <p class="text-lg font-bold leading-tight line-clamp-3 drop-shadow">{game.title}</p>
        {#if game.year}<p class="text-sm text-gray-400">{game.year}</p>{/if}
      </div>
    {/if}
  </div>

  <!-- Main content -->
  <div class="relative flex flex-col lg:flex-row px-4 sm:px-6 md:px-12 mt-16 sm:mt-[5rem] md:mt-[7rem] gap-6 sm:gap-10 pb-10">
    <div class="flex-1 space-y-6">

      <Tabs tabs={["Details", "Storyline", "Extras", "Trophies", "Screenshots", "Artworks"]} bind:active={activeTab} label="game sections" />


      <!-- Tab content -->
      {#if activeTab === "Details"}
        <div class="bg-gray-800 p-4 sm:p-6 md:p-8 rounded-lg shadow-lg space-y-4 animate-fadeIn">
          <h1 class="text-xl sm:text-2xl md:text-3xl font-bold">{game.title} {#if game.year}<span class="text-gray-400 text-lg md:text-xl">({game.year})</span>{/if}</h1>
          <p class="flex flex-wrap items-center gap-2 text-sm">
            <strong>Played on:</strong>
            {#each systemLabels(game.played_on, $systems) as label}
              <span class="rounded bg-blue-600/80 px-2 py-0.5 text-xs">{label}</span>
            {:else}
              <span class="text-gray-400">not set</span>
            {/each}
            <button type="button" class="px-1 py-1 text-blue-400 hover:underline" on:click={() => (editingSystems = true)}>
              {game.played_on?.length ? "Change" : "Choose"}
            </button>
          </p>
          <p class="text-gray-300">{game.summary || "No summary available."}</p>
          <div class="grid grid-cols-1 min-[420px]:grid-cols-2 sm:grid-cols-3 gap-x-4 gap-y-2 sm:gap-4 mt-4 max-sm:text-sm text-sm">
            <p><strong>Released:</strong> {formatDate(game.release_date) || game.year || "-"}</p>
            <p><strong>Genres:</strong> {listOrDash(game.genres)}</p>
            <p><strong>Modes:</strong> {listOrDash(game.game_modes)}</p>
            <p><strong>Platforms:</strong> {listOrDash(game.platforms)}</p>
            <p><strong>Rating:</strong> {ratingLine(game.rating, game.rating_count)}</p>
            <p><strong>Critics:</strong> {ratingLine(game.aggregated_rating, game.aggregated_rating_count)}</p>
            <p><strong>Companies:</strong> {listOrDash(game.involved_companies)}</p>
            <p><strong>Collection:</strong> {game.collection || "-"}</p>
            <p><strong>Franchise:</strong> {game.franchise || "-"}</p>
          </div>
        </div>
      {/if}

      <!-- Storyline -->
      {#if activeTab === "Storyline"}
        <div class="bg-gray-800 p-4 sm:p-6 md:p-8 rounded-lg shadow-lg animate-fadeIn">
          <h2 class="text-xl md:text-2xl font-semibold mb-2">Storyline</h2>
          {#if game.storyline}
            <p class="text-gray-300 whitespace-pre-line">{game.storyline}</p>
          {:else}
            <p class="text-gray-400">No storyline available.</p>
          {/if}
        </div>
      {/if}

{#if activeTab === "Extras"}
<div class="bg-gray-800 p-4 sm:p-6 md:p-8 rounded-lg shadow-lg animate-fadeIn space-y-6">
  <h2 class="text-xl font-semibold mb-4">Extras</h2>

  {#if extras.length}
    <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
      {#each extras as [name, list]}
        <div class="bg-gray-700 p-4 rounded-lg shadow-inner">
          <h3 class="font-semibold mb-2">{name}</h3>
          <ul class="list-disc list-inside max-h-40 overflow-auto text-gray-200 text-sm">
            {#each list as entry}<li>{entry}</li>{/each}
          </ul>
        </div>
      {/each}
    </div>
  {:else}
    <p class="text-gray-400">No extras available.</p>
  {/if}
</div>
{/if}


      {#if activeTab === "Trophies"}
        <div class="bg-gray-800 p-4 sm:p-6 md:p-8 rounded-lg shadow-lg animate-fadeIn">
          <h2 class="text-xl font-semibold mb-2">Trophies / Achievements</h2>
          <p class="text-gray-400">🚧 Coming soon...</p>
        </div>
      {/if}

      {#if activeTab === "Screenshots"}
        <div class="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-3 sm:gap-6 animate-fadeIn">
          {#if game.screenshots?.length > 0}
            {#each game.screenshots.slice(0,12) as img, i}
              <button
                type="button"
                class="p-0 bg-transparent border-none rounded-lg shadow-lg transform transition-transform duration-300 hover:scale-105 hover:-rotate-1 cursor-pointer"
                on:click={() => openLightbox(game.screenshots, i)}
                aria-label="View screenshot from {game.title}"
              >
                <img loading="lazy" decoding="async" on:error={(e) => onImgError(e, img)} src={igdb(img, "t_screenshot_med")}
                  alt="Screenshot from {game.title}"
                  class="rounded-lg w-full h-auto"
                />
              </button>
            {/each}
          {:else}
            <p class="text-gray-400">No screenshots available.</p>
          {/if}
        </div>
      {/if}

      {#if activeTab === "Artworks"}
        <div class="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-3 sm:gap-6 animate-fadeIn">
          {#if game.artworks?.length > 0}
            {#each game.artworks.slice(0,12) as art, i}
              <button
                type="button"
                class="p-0 bg-transparent border-none rounded-lg shadow-lg transform transition-transform duration-300 hover:scale-105 hover:-rotate-1 cursor-pointer"
                on:click={() => openLightbox(game.artworks, i)}
                aria-label="View artwork from {game.title}"
              >
                <img loading="lazy" decoding="async" on:error={(e) => onImgError(e, art)} src={igdb(art, "t_screenshot_med")}
                  alt="Artwork from {game.title}"
                  class="rounded-lg w-full h-auto"
                />
              </button>
            {/each}
          {:else}
            <p class="text-gray-400">No artworks available.</p>
          {/if}
        </div>
      {/if}
    </div>
  </div>

  {#if editingSystems}
    <GameSystemsDialog
      igdbId={game.igdb_id}
      title={game.title}
      year={game.year}
      cover={game.cover ? igdb(game.cover, "t_cover_big") : null}
      selected={game.played_on ?? []}
      save={saveSystems}
      on:close={() => (editingSystems = false)}
    />
  {/if}

  <!-- Lightbox -->
  {#if showLightbox}
        <Lightbox images={lightboxImages} bind:index={currentIndex} alt="Image from {game.title}" on:close={closeLightbox} />
      {/if}
</main>
{:else}
<main class="relative z-10 min-h-screen">
  <DetailMissing label="game" endpoint="games" />
</main>
{/if}

