<script lang="ts">
  import ParticleBackground from "$lib/components/ParticleBackground.svelte";
  import Tabs from "$lib/components/Tabs.svelte";
  import DetailMissing from "$lib/components/DetailMissing.svelte";
  import BackButton from "$lib/components/BackButton.svelte";
  import { comicvine, onImgError } from "$lib/img";
  import { formatDate, pageTitle } from "$lib/media";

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
<div class="relative w-full h-52 sm:h-64 md:h-80 lg:h-96 z-10">
  <!-- Back Arrow -->
  <BackButton endpoint="comics" item={comic} />

  <!-- Cover -->
  {#if comic.poster}
    <img
      src={comicvine(comic.poster)}
      on:error={(e) => onImgError(e, comic.poster)}
      decoding="async"
      fetchpriority="high"
      alt={comic.title}
      class="absolute left-4 sm:left-6 bottom-[-3rem] sm:bottom-[-4rem] md:bottom-[-6rem] w-28 sm:w-44 md:w-56 rounded-lg shadow-2xl border-2 sm:border-4 border-gray-900 z-20"
    />
  {/if}
    {#if comic.poster}
      <div class="absolute left-36 right-4 bottom-[-2.75rem] z-20 sm:hidden" aria-hidden="true">
        <p class="text-lg font-bold leading-tight line-clamp-3 drop-shadow">{comic.title}</p>
        {#if comic.year}<p class="text-sm text-gray-400">{comic.year}</p>{/if}
      </div>
    {/if}
</div>

  <!-- Main content -->
<div class="relative flex flex-col lg:flex-row px-4 sm:px-6 md:px-12 mt-16 sm:mt-[5rem] md:mt-[7rem] gap-6 sm:gap-10 pb-10">
  <div class="flex-1 space-y-6">

<Tabs tabs={["Details", "Issues"]} bind:active={activeTab} label="comic sections" />


    <!-- Tab content -->
    <div class="mt-2"></div>

    {#if activeTab === "Details"}
    <div class="bg-gray-800 p-4 sm:p-6 md:p-8 rounded-lg shadow-lg space-y-4 animate-fadeIn">
      <h1 class="text-xl sm:text-2xl md:text-3xl font-bold">
        {comic.title}
        {#if comic.year}<span class="text-gray-400 text-lg md:text-xl">({comic.year})</span>{/if}
      </h1>

      <p class="text-gray-300">{comic.summary || "-"}</p>

      <div class="grid grid-cols-1 min-[420px]:grid-cols-2 sm:grid-cols-3 gap-x-4 gap-y-2 sm:gap-4 mt-4 max-sm:text-sm">
        <p><strong>Released:</strong> {formatDate(comic.release_date) || comic.year || "-"}</p>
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
    <div class="bg-gray-800 p-4 sm:p-6 rounded-lg text-gray-300 animate-fadeIn">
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
  <DetailMissing label="comic" endpoint="comics" />
</main>
{/if}

