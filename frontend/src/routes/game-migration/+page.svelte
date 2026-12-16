<script lang="ts">
  // TEMP(game-migration): one-time page to say where the games already in the library were played,
  // and to merge copies of the same game. Delete together with backend/app/routes/game_migration.py
  // and every line marked TEMP(game-migration).
  import { onMount } from "svelte";
  import { apiFetch, errorMessage } from "$lib/api";
  import { igdb } from "$lib/img";
  import { toast } from "$lib/toast";
  import GameSystemPicker from "$lib/components/GameSystemPicker.svelte";

  type Copy = { id: string; title: string; year: number | null; cover: string | null; platforms: string[]; played_on: string[] };
  type Row = { games: Copy[]; suggested: string[]; selected: string[] };

  let rows: Row[] = [];
  let state: "loading" | "ok" | "error" = "loading";
  let error = "";
  let saving = false;

  const uniq = (keys: string[]) => [...new Set(keys)];
  function toRow(games: Copy[], suggested: string[]): Row {
    const answered = uniq(games.flatMap((g) => g.played_on));
    // only one possibility (a PS3 exclusive): already filled in
    return { games, suggested, selected: answered.length ? answered : suggested.length === 1 ? suggested : [] };
  }

  async function load() {
    state = "loading";
    try {
      const res = await apiFetch("/game-migration/");
      if (!res.ok) throw new Error(await errorMessage(res, "Couldn't load your games."));
      rows = (await res.json()).map((r: Row) => toRow(r.games, r.suggested));
      state = "ok";
    } catch (err) {
      error = err instanceof TypeError ? "Couldn't reach the server." : (err as Error).message;
      state = "error";
    }
  }
  onMount(load);

  const split = (row: Row) =>
    (rows = rows.flatMap((r) => (r === row ? row.games.map((g) => toRow([g], row.suggested)) : [r])));

  $: ready = rows.filter((r) => r.selected.length);
  $: merging = ready.reduce((n, r) => n + r.games.length - 1, 0);

  async function save() {
    const sent = ready;
    if (merging && !confirm(`${merging} duplicate ${merging === 1 ? "copy" : "copies"} will be removed from your library, keeping one of each game. Continue?`)) return;
    saving = true;
    try {
      const res = await apiFetch("/game-migration/", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(sent.map((r) => ({ keep: r.games[0].id, remove: r.games.slice(1).map((g) => g.id), played_on: r.selected }))),
      });
      if (!res.ok) throw new Error(await errorMessage(res, "Couldn't save."));
      const done = new Set(sent.map((r) => r.games[0].id));
      rows = rows.filter((r) => !done.has(r.games[0].id));
      toast(`Saved ${sent.length} ${sent.length === 1 ? "game" : "games"}`, "success");
    } catch (err) {
      toast(err instanceof TypeError ? "Couldn't reach the server." : (err as Error).message, "error");
    } finally {
      saving = false;
    }
  }
</script>

<svelte:head><title>Sort out your games · NerdTracker</title></svelte:head>

<main class="min-h-screen bg-gray-900 text-gray-100">
  <div class="mx-auto max-w-3xl space-y-4 px-4 py-5 sm:py-10">
    <div class="pr-14">
      <a href="/?tab=games" class="inline-flex py-2 text-sm text-blue-400 hover:underline">← Back to Games</a>
      <h1 class="text-2xl font-bold text-blue-400 sm:text-3xl">Where did you play these?</h1>
      <p class="mt-2 text-sm text-gray-400">
        Pick one or more platforms per game, then save. You can do some now and the rest later. A PS4 copy played on a PS5 counts as PS4.
      </p>
    </div>

    {#if state === "loading"}
      <p class="py-10 text-center text-gray-400" role="status">Looking up your games…</p>
    {:else if state === "error"}
      <p class="text-red-400" role="alert">{error} <button type="button" class="text-blue-400 hover:underline" on:click={load}>Try again</button></p>
    {:else if !rows.length}
      <p class="py-10 text-center text-gray-300">All done! Every game says where you played it.</p>
    {:else}
      <ul class="space-y-4">
        {#each rows as row (row.games[0].id)}
          <li class="space-y-3 rounded-xl border bg-gray-800 p-4 {row.selected.length ? 'border-blue-500/60' : 'border-transparent'}">
            <div class="flex items-start gap-3">
              {#if row.games[0].cover}<img src={igdb(row.games[0].cover, "t_cover_big")} alt="" loading="lazy" class="h-16 w-12 shrink-0 rounded bg-gray-700 object-cover" />{/if}
              <div class="min-w-0">
                <h2 class="font-semibold">{row.games[0].title} {#if row.games[0].year}<span class="font-normal text-gray-400">({row.games[0].year})</span>{/if}</h2>
                {#if row.games.length > 1}
                  <p class="mt-1 text-sm text-amber-300">You have {row.games.length} copies. They'll become this one:</p>
                  <ul class="text-xs text-gray-400">
                    {#each row.games.slice(1) as g}<li>{g.title}{g.year ? ` (${g.year})` : ""}{g.platforms.length ? ` · ${g.platforms.join(", ")}` : ""}</li>{/each}
                  </ul>
                  <button type="button" class="py-1 text-sm text-blue-400 hover:underline" on:click={() => split(row)}>Keep them separate</button>
                {/if}
              </div>
            </div>
            <GameSystemPicker suggested={row.suggested} bind:selected={row.selected} />
          </li>
        {/each}
      </ul>

      <div class="sticky bottom-3 flex items-center justify-between gap-3 rounded-xl border border-gray-700 bg-gray-900/95 p-3 shadow-2xl">
        <p class="text-sm text-gray-400" aria-live="polite">{ready.length} of {rows.length} ready</p>
        <button type="button" on:click={save} disabled={saving || !ready.length} class="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold hover:bg-blue-500 disabled:opacity-50">
          {saving ? "Saving…" : `Save ${ready.length} ${ready.length === 1 ? "game" : "games"}`}
        </button>
      </div>
    {/if}
  </div>
</main>
