
<script lang="ts">
  import ParticleBackground from "$lib/components/ParticleBackground.svelte";
  import Tabs from "$lib/components/Tabs.svelte";
  import DetailMissing from "$lib/components/DetailMissing.svelte";
  import BackButton from "$lib/components/BackButton.svelte";
  import Lightbox from "$lib/components/Lightbox.svelte";
  import EpisodeBrowser from "$lib/components/EpisodeBrowser.svelte";
  import YouTubeEmbed from "$lib/components/YouTubeEmbed.svelte";
  import { tmdb, onImgError } from "$lib/img";
  import { formatDate, formatScore, listOrDash, pageTitle, ratingLine } from "$lib/media";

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
  <div class="relative w-full h-52 sm:h-64 md:h-80 lg:h-96 z-10">
    {#if anime.backdrop}
      <div
        class="absolute inset-0 bg-cover bg-top before:content-[''] before:absolute before:inset-0 before:bg-gradient-to-t before:from-gray-900 before:via-transparent"
        style="background-image: url('{tmdb(anime.backdrop, "w1280")}')"
      ></div>
    {/if}

    <!-- Back Arrow -->
    <BackButton endpoint="animes" item={anime} />

    <!-- Poster -->
    {#if anime.poster}
      <img
        src={tmdb(anime.poster, "w500")}
      on:error={(e) => onImgError(e, anime.poster)}
      decoding="async"
      fetchpriority="high"
        alt={anime.title}
        class="absolute left-4 sm:left-6 bottom-[-3rem] sm:bottom-[-4rem] md:bottom-[-6rem] w-28 sm:w-44 md:w-56 rounded-lg shadow-2xl border-2 sm:border-4 border-gray-900 z-20"
      />
    {/if}
    {#if anime.poster}
      <div class="absolute left-36 right-4 bottom-[-2.75rem] z-20 sm:hidden" aria-hidden="true">
        <p class="text-lg font-bold leading-tight line-clamp-3 drop-shadow">{anime.title}</p>
        {#if anime.year}<p class="text-sm text-gray-400">{anime.year}</p>{/if}
      </div>
    {/if}
  </div>

  <!-- Main content -->
  <div class="relative flex flex-col lg:flex-row px-4 sm:px-6 md:px-12 mt-16 sm:mt-[5rem] md:mt-[7rem] gap-6 sm:gap-10 pb-10">
    <div class="flex-1 space-y-6">

      <Tabs tabs={["Details", "Episodes", "Screenshots", "Videos"]} bind:active={activeTab} label="anime sections" />


      <!-- Tab content -->
      <div class="mt-2"></div>
      {#if activeTab === "Details"}
        <div class="bg-gray-800 p-4 sm:p-6 md:p-8 rounded-lg shadow-lg space-y-4 animate-fadeIn">
          <h1 class="text-xl sm:text-2xl md:text-3xl font-bold">{anime.title} {#if anime.year}<span class="text-gray-400 text-lg md:text-xl">({anime.year})</span>{/if}</h1>
          <p class="text-gray-300">{anime.overview || "-"}</p>
          <div class="grid grid-cols-1 min-[420px]:grid-cols-2 sm:grid-cols-3 gap-x-4 gap-y-2 sm:gap-4 mt-4 max-sm:text-sm">
            <p><strong>Released:</strong> {formatDate(anime.release_date) || anime.year || "-"}</p>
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
        <div class="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-3 sm:gap-6">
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
        <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 sm:gap-8">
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
  <DetailMissing label="anime" endpoint="animes" />
</main>
{/if}

