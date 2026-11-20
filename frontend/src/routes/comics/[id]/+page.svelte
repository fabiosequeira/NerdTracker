<script lang="ts">
  import ParticleBackground from "$lib/components/ParticleBackground.svelte";
  import Tabs from "$lib/components/Tabs.svelte";
  import DetailMissing from "$lib/components/DetailMissing.svelte";
  import { comicvine, onImgError } from "$lib/img";
  import { pageTitle } from "$lib/media";

  export let data: any;
  $: comic = data.item;
  let activeTab = "Details";

</script>

<!-- Particle background -->
<ParticleBackground />

<svelte:head><title>{comic ? pageTitle(comic.title, comic.year) : "Not found · NerdTracker"}</title></svelte:head>

{#if comic}
<main class="min-h-screen bg-gray-900 text-gray-100">

<!-- Hero/Backdrop -->
<div class="relative w-full h-64 md:h-80 lg:h-96 z-10">
  <!-- Back Arrow -->
  <a href="/" aria-label="Go back to comics list" class="absolute top-4 left-4 md:top-6 md:left-6 bg-black/50 rounded-full p-2 hover:bg-black/70 transition z-20">
    <svg xmlns="http://www.w3.org/2000/svg" class="h-6 w-6 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor">
      <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 19l-7-7 7-7" />
    </svg>
  </a>

  <!-- Cover -->
  {#if comic.poster}
    <img
      src={comicvine(comic.poster)}
      on:error={(e) => onImgError(e, comic.poster)}
      decoding="async"
      fetchpriority="high"
      alt={comic.title}
      class="absolute left-6 bottom-[-4rem] md:bottom-[-6rem] w-44 md:w-56 rounded-lg shadow-2xl border-4 border-gray-900 z-20"
    />
  {/if}
</div>

  <!-- Main content -->
<div class="flex flex-col lg:flex-row px-6 md:px-12 mt-[5rem] md:mt-[7rem] gap-10">
  <div class="flex-1 space-y-6">

<Tabs tabs={["Details", "Issues"]} bind:active={activeTab} label="comic sections" />


    <!-- Tab content -->
    <div class="mt-2"></div>

    {#if activeTab === "Details"}
    <div class="bg-gray-800 p-6 md:p-8 rounded-lg shadow-lg space-y-4 animate-fadeIn">
      <h1 class="text-2xl md:text-3xl font-bold">
        {comic.title}
        {#if comic.year}<span class="text-gray-400 text-lg md:text-xl">({comic.year})</span>{/if}
      </h1>

      <p class="text-gray-300">{comic.summary || "-"}</p>

      <div class="grid grid-cols-2 sm:grid-cols-3 gap-4 mt-4">
        <p><strong>Publisher:</strong> {comic.publisher ?? "-"}</p>
        <p><strong>Issues:</strong> {comic.count_of_issues ?? "-"}</p>
        <p><strong>ComicVine ID:</strong> {comic.comicvine_id ?? "-"}</p>
        {#if comic.site_detail_url?.startsWith("https://")}
        <p><a href={comic.site_detail_url} target="_blank" rel="noopener noreferrer" class="text-blue-400 hover:underline">View on ComicVine ↗</a></p>
        {/if}
      </div>
    </div>
    {/if}

    {#if activeTab === "Issues"}
    <div class="bg-gray-800 p-6 rounded-lg text-gray-300 animate-fadeIn">
      <p>This comic has <strong>{comic.count_of_issues ?? 0}</strong> issues.</p>
      <p class="text-sm text-gray-400 mt-2">
        (Coming soon.)
      </p>
    </div>
    {/if}

  </div>
</div>
</main>
{:else}
<main class="relative z-10 min-h-screen">
  <DetailMissing label="comic" />
</main>
{/if}

