
<script lang="ts">
  import ParticleBackground from "$lib/components/ParticleBackground.svelte";
  import Tabs from "$lib/components/Tabs.svelte";
  import DetailMissing from "$lib/components/DetailMissing.svelte";
  import Lightbox from "$lib/components/Lightbox.svelte";
  import EpisodeBrowser from "$lib/components/EpisodeBrowser.svelte";
  import YouTubeEmbed from "$lib/components/YouTubeEmbed.svelte";
  import { tmdb, onImgError } from "$lib/img";
  import { formatScore, listOrDash, pageTitle, ratingLine } from "$lib/media";

  export let data: any;
  $: anime = data.item;
  let activeTab = "Details";


  let showLightbox = false;
  let currentIndex = 0;
  const openLightbox = (i: number) => { currentIndex = i; showLightbox = true; };
  const closeLightbox = () => (showLightbox = false);
</script>



  <!-- Particle background -->
  <ParticleBackground />

<svelte:head><title>{anime ? pageTitle(anime.title, anime.year) : "Not found · NerdTracker"}</title></svelte:head>

{#if anime}
<main class="min-h-screen bg-gray-900 text-gray-100">

  <!-- Hero/Backdrop -->
  <div class="relative w-full h-64 md:h-80 lg:h-96 z-10">
    {#if anime.backdrop}
      <div
        class="absolute inset-0 bg-cover bg-top before:content-[''] before:absolute before:inset-0 before:bg-gradient-to-t before:from-gray-900 before:via-transparent"
        style="background-image: url('{tmdb(anime.backdrop, "w1280")}')"
      ></div>
    {/if}

    <!-- Back Arrow -->
    <a href="/" aria-label="Go back to anime list" class="absolute top-4 left-4 md:top-6 md:left-6 bg-black/50 rounded-full p-2 hover:bg-black/70 transition z-20">
      <svg xmlns="http://www.w3.org/2000/svg" class="h-6 w-6 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor">
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 19l-7-7 7-7" />
      </svg>
    </a>

    <!-- Poster -->
    {#if anime.poster}
      <img
        src={tmdb(anime.poster, "w500")}
      on:error={(e) => onImgError(e, anime.poster)}
      decoding="async"
      fetchpriority="high"
        alt={anime.title}
        class="absolute left-6 bottom-[-4rem] md:bottom-[-6rem] w-44 md:w-56 rounded-lg shadow-2xl border-4 border-gray-900 z-20"
      />
    {/if}
  </div>

  <!-- Main content -->
  <div class="flex flex-col lg:flex-row px-6 md:px-12 mt-[5rem] md:mt-[7rem] gap-10">
    <div class="flex-1 space-y-6">

      <Tabs tabs={["Details", "Episodes", "Screenshots", "Videos"]} bind:active={activeTab} label="anime sections" />


      <!-- Tab content -->
      <div class="mt-2"></div>
      {#if activeTab === "Details"}
        <div class="bg-gray-800 p-6 md:p-8 rounded-lg shadow-lg space-y-4 animate-fadeIn">
          <h1 class="text-2xl md:text-3xl font-bold">{anime.title} {#if anime.year}<span class="text-gray-400 text-lg md:text-xl">({anime.year})</span>{/if}</h1>
          <p class="text-gray-300">{anime.overview || "-"}</p>
          <div class="grid grid-cols-2 sm:grid-cols-3 gap-4 mt-4">
            <p><strong>Genres:</strong> {listOrDash(anime.genres)}</p>
            <p><strong>Rating:</strong> {ratingLine(anime.rating, anime.rating_count)}</p>
            <p><strong>Seasons:</strong> {anime.seasons ?? "-"}</p>
            <p><strong>Episodes:</strong> {anime.episodes ?? "-"}</p>
            <p><strong>Popularity:</strong> {formatScore(anime.popularity)}</p>
            <p><strong>Adult:</strong> {anime.adult ? "Yes" : "No"}</p>
            <p><strong>IMDb:</strong> {anime.imdb_id ?? "-"}</p>
            <p><strong>TMDb:</strong> {anime.tmdb_id ?? "-"}</p>
          </div>
        </div>
      {/if}

      {#if activeTab === "Episodes"}
        <div class="animate-fadeIn"><EpisodeBrowser episodes={anime.episodes_list ?? []} /></div>
      {/if}



      {#if activeTab === "Screenshots"}
        <div class="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-6">
          {#if anime.images?.length > 0}
            {#each anime.images.slice(0,12) as img, i}
              <button
                type="button"
                class="p-0 bg-transparent border-none rounded-lg shadow-lg transform transition-transform duration-300 hover:scale-105 hover:-rotate-1 cursor-pointer"
                on:click={() => openLightbox(i)}
                aria-label={`Open screenshot ${i + 1} from ${anime.title}`}
              >
                <img loading="lazy" decoding="async" on:error={(e) => onImgError(e, img)} src={tmdb(img, "w500")}
                  alt={`Screenshot ${i + 1} from ${anime.title}`}
                  class="rounded-lg w-full h-auto"
                  draggable="false"
                />
              </button>
            {/each}
          {:else}
            <p class="text-gray-400">No screenshots available.</p>
          {/if}
        </div>

        <!-- Lightbox -->
        {#if showLightbox}
        <Lightbox images={anime.images} bind:index={currentIndex} alt="Screenshot from {anime.title}" on:close={closeLightbox} />
      {/if}
      {/if}

      {#if activeTab === "Videos"}
        <div class="grid grid-cols-1 sm:grid-cols-3 gap-8">
          {#if anime.videos?.length > 0}
            {#each anime.videos.slice(0,6) as vid}
              <div class="aspect-video rounded-lg overflow-hidden shadow-lg transform transition-transform duration-300 hover:scale-105 hover:shadow-xl">
                <YouTubeEmbed id={vid.key} title={`Video for ${anime.title}`} />
              </div>
            {/each}
          {:else}
            <p class="text-gray-400">No videos available.</p>
          {/if}
        </div>
      {/if}
    </div>
  </div>
</main>
{:else}
<main class="relative z-10 min-h-screen">
  <DetailMissing label="anime" />
</main>
{/if}

