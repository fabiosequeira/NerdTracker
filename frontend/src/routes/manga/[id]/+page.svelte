<script lang="ts">
  import ParticleBackground from "$lib/components/ParticleBackground.svelte";
  import Tabs from "$lib/components/Tabs.svelte";
  import DetailMissing from "$lib/components/DetailMissing.svelte";
  import YouTubeEmbed from "$lib/components/YouTubeEmbed.svelte";
  import { listOrDash, pageTitle } from "$lib/media";

  export let data: any;
  $: manga = data.item;
  let activeTab = "Details";

</script>

<!-- Particle background -->
<ParticleBackground />

<svelte:head><title>{manga ? pageTitle(manga.title, manga.year) : "Not found · NerdTracker"}</title></svelte:head>

{#if manga}
<main class="min-h-screen bg-gray-900 text-gray-100">

<!-- Hero/Backdrop -->
  <div class="relative w-full h-64 md:h-80 lg:h-96 z-10">
    {#if manga.banner_image}
      <div
        class="absolute inset-0 bg-cover bg-top before:content-[''] before:absolute before:inset-0 before:bg-gradient-to-t before:from-gray-900 before:via-transparent"
        style="background-image: url('{manga.banner_image}')"
      ></div>
    {/if}

    <!-- Back Arrow -->
    <a href="/" aria-label="Go back to manga list" class="absolute top-4 left-4 md:top-6 md:left-6 bg-black/50 rounded-full p-2 hover:bg-black/70 transition z-20">
      <svg xmlns="http://www.w3.org/2000/svg" class="h-6 w-6 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor">
        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 19l-7-7 7-7" />
      </svg>
    </a>
  <!-- Poster -->
  {#if manga.poster}
    <img
      src={manga.poster}
      alt={manga.title}
      class="absolute left-6 bottom-[-4rem] md:bottom-[-6rem] w-44 md:w-56 rounded-lg shadow-2xl border-4 border-gray-900 z-20"
    />
  {/if}
</div>

  <!-- Main content -->
<div class="flex flex-col lg:flex-row px-6 md:px-12 mt-[5rem] md:mt-[7rem] gap-10">
  <div class="flex-1 space-y-6">

<Tabs tabs={["Details", "Trailer"]} bind:active={activeTab} label="manga sections" />


    <!-- Tab content -->
    <div class="mt-2"></div>

    {#if activeTab === "Details"}
    <div class="bg-gray-800 p-6 md:p-8 rounded-lg shadow-lg space-y-4 animate-fadeIn">
      <h1 class="text-2xl md:text-3xl font-bold">
        {manga.title}
        {#if manga.year}<span class="text-gray-400 text-lg md:text-xl">({manga.year})</span>{/if}
      </h1>

      <p class="text-gray-300">{manga.summary || "-"}</p>

      <div class="grid grid-cols-2 sm:grid-cols-3 gap-4 mt-4">
        <p><strong>AniList ID:</strong> {manga.anilist_id ?? "-"}</p>
        <p><strong>Title Native:</strong> {manga.title_native ?? "-"}</p>
        <p><strong>Title Romaji:</strong> {manga.title_romaji ?? "-"}</p>
        <p><strong>Year of Release:</strong> {manga.year ?? "-"}</p>
        <p><strong>Genres:</strong> {listOrDash(manga.genres)}</p>
        <p><strong>Average Score:</strong> {manga.average_score ?? "-"}</p>

      </div>
    </div>
    {/if}

    {#if activeTab === "Trailer"}
      <div class="grid grid-cols-1 justify-items-center gap-8">
        {#if manga.trailer_id}
          <div class="aspect-video rounded-lg overflow-hidden shadow-lg transform transition-transform duration-300 hover:scale-105 hover:shadow-xl w-full max-w-3xl">
            <YouTubeEmbed id={manga.trailer_id} title={`Trailer for ${manga.title}`} />
          </div>
        {:else}
          <p class="text-gray-400">No trailer available.</p>
        {/if}
      </div>
    {/if}



  </div>
</div>
</main>
{:else}
<main class="relative z-10 min-h-screen">
  <DetailMissing label="manga" />
</main>
{/if}

