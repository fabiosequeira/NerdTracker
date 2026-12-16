<script lang="ts">
  import ParticleBackground from "$lib/components/ParticleBackground.svelte";
  import Tabs from "$lib/components/Tabs.svelte";
  import DetailMissing from "$lib/components/DetailMissing.svelte";
  import BackButton from "$lib/components/BackButton.svelte";
  import YouTubeEmbed from "$lib/components/YouTubeEmbed.svelte";
  import { formatDate, listOrDash, pageTitle } from "$lib/media";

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
  <div class="relative w-full h-52 sm:h-64 md:h-80 lg:h-96 z-10">
    {#if manga.banner_image}
      <div
        class="absolute inset-0 bg-cover bg-top before:content-[''] before:absolute before:inset-0 before:bg-gradient-to-t before:from-gray-900 before:via-transparent"
        style="background-image: url('{manga.banner_image}')"
      ></div>
    {/if}

    <!-- Back Arrow -->
    <BackButton endpoint="manga" item={manga} />
  <!-- Poster -->
  {#if manga.poster}
    <img
      src={manga.poster}
      alt={manga.title}
      class="absolute left-4 sm:left-6 bottom-[-3rem] sm:bottom-[-4rem] md:bottom-[-6rem] w-28 sm:w-44 md:w-56 rounded-lg shadow-2xl border-2 sm:border-4 border-gray-900 z-20"
    />
  {/if}
    {#if manga.poster}
      <div class="absolute left-36 right-4 bottom-[-2.75rem] z-20 sm:hidden" aria-hidden="true">
        <p class="text-lg font-bold leading-tight line-clamp-3 drop-shadow">{manga.title}</p>
        {#if manga.year}<p class="text-sm text-gray-400">{manga.year}</p>{/if}
      </div>
    {/if}
</div>

  <!-- Main content -->
<div class="relative flex flex-col lg:flex-row px-4 sm:px-6 md:px-12 mt-16 sm:mt-[5rem] md:mt-[7rem] gap-6 sm:gap-10 pb-10">
  <div class="flex-1 space-y-6">

<Tabs tabs={["Details", "Trailer"]} bind:active={activeTab} label="manga sections" />


    <!-- Tab content -->
    <div class="mt-2"></div>

    {#if activeTab === "Details"}
    <div class="bg-gray-800 p-4 sm:p-6 md:p-8 rounded-lg shadow-lg space-y-4 animate-fadeIn">
      <h1 class="text-xl sm:text-2xl md:text-3xl font-bold">
        {manga.title}
        {#if manga.year}<span class="text-gray-400 text-lg md:text-xl">({manga.year})</span>{/if}
      </h1>

      <p class="text-gray-300">{manga.summary || "-"}</p>

      <div class="grid grid-cols-1 min-[420px]:grid-cols-2 sm:grid-cols-3 gap-x-4 gap-y-2 sm:gap-4 mt-4 max-sm:text-sm">
        <p><strong>Released:</strong> {formatDate(manga.release_date) || manga.year || "-"}</p>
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
  <DetailMissing label="manga" endpoint="manga" />
</main>
{/if}

