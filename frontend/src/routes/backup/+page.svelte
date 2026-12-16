<script lang="ts">
  // Backup & restore: download the whole database as one JSON file, or restore from one.
  // The file format is documented in backend/app/routes/backup.py.
  import { onMount } from "svelte";
  import { API_BASE, clearListCache } from "$lib/api";
  import { backToLibrary } from "$lib/nav";
  import { formatTimestamp } from "$lib/media";
  import { toast } from "$lib/toast";

  const NAMES: Record<string, string> = {
    movies: "Movies", shows: "Shows", anime: "Anime", games: "Games", comics: "Comics",
    manga: "Manga", books: "Books", audiobooks: "Audiobooks",
    catalog_keys: "Book/audiobook identifiers (internal)",
  };
  const label = (name: string) => NAMES[name] ?? name;

  // --- Export ---------------------------------------------------------------------------------
  let exporting = false;
  let lastExport = "";
  onMount(() => {
    try { lastExport = localStorage.getItem("nt:lastExport") ?? ""; } catch { /* storage unavailable */ }
  });

  async function downloadBackup(): Promise<boolean> {
    exporting = true;
    try {
      const res = await fetch(`${API_BASE}/backup/export`, { cache: "no-store" });
      if (!res.ok) throw new Error(String(res.status));
      const blob = await res.blob();
      const stamp = new Date().toISOString().slice(0, 16).replace("T", "-").replace(":", "");
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = `nerdtracker-backup-${stamp}.json`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(a.href), 10_000);
      lastExport = new Date().toISOString();
      try { localStorage.setItem("nt:lastExport", lastExport); } catch { /* storage unavailable */ }
      return true;
    } catch {
      toast("Couldn't download the backup. Is the server reachable?", "error");
      return false;
    } finally {
      exporting = false;
    }
  }

  // --- Import ---------------------------------------------------------------------------------
  type Summary = { exportedAt: string; counts: [string, number][]; total: number };
  let file: File | null = null;
  let summary: Summary | null = null;
  let fileError = "";
  let mode: "replace" | "merge" = "replace";
  let safetyCopy = true;
  let restoring = false;
  let result: { mode: string; collections: Record<string, Record<string, number>> } | null = null;

  async function onFile(e: Event) {
    const input = e.currentTarget as HTMLInputElement;
    file = input.files?.[0] ?? null;
    summary = null;
    fileError = "";
    result = null;
    if (!file) return;
    try {
      const data = JSON.parse(await file.text());
      if (data?.format !== "nerdtracker-backup") throw new Error("This isn't a NerdTracker backup file.");
      if (typeof data.collections !== "object" || !data.collections) throw new Error("The file has no data in it.");
      const counts = Object.entries(data.collections as Record<string, unknown[]>).map(
        ([name, docs]) => [name, Array.isArray(docs) ? docs.length : 0] as [string, number]
      );
      summary = { exportedAt: data.exported_at ?? "", counts, total: counts.reduce((n, [, c]) => n + c, 0) };
    } catch (err) {
      fileError = err instanceof SyntaxError ? "That file isn't valid JSON." : (err as Error).message;
    }
  }

  async function restore() {
    if (!file || !summary) return;
    const what = mode === "replace"
      ? "Replace your library with this backup? Anything added after it was made will be removed."
      : "Merge this backup into your library? Items in both will be overwritten with the backup's version.";
    if (!confirm(what)) return;

    restoring = true;
    try {
      if (safetyCopy && !(await downloadBackup())) return; // no safety copy, no restore
      const res = await fetch(`${API_BASE}/backup/import?mode=${mode}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: file,
      });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(body.detail || `Restore failed (${res.status})`);
      result = body;
      clearListCache();
      toast("Backup restored", "success");
    } catch (err) {
      toast((err as Error).message || "Restore failed.", "error");
    } finally {
      restoring = false;
    }
  }

  const describe = (r: Record<string, number>) =>
    "restored" in r ? `${r.restored} restored` : `${r.added} added, ${r.updated} updated`;
</script>

<svelte:head><title>Backup &amp; restore · NerdTracker</title></svelte:head>

<main class="min-h-screen bg-gray-900 text-gray-100">
  <div class="mx-auto max-w-2xl px-4 py-5 sm:py-10 space-y-6">
    <a href="/" on:click={backToLibrary} class="inline-flex py-2 text-sm text-blue-400 hover:underline">← Back to NerdTracker</a>
    <h1 class="text-2xl sm:text-3xl font-bold text-blue-400">Backup &amp; restore</h1>

    <!-- Export -->
    <section class="rounded-xl bg-gray-800 p-4 sm:p-6 space-y-3" aria-labelledby="export-h">
      <h2 id="export-h" class="text-lg font-semibold">Download a backup</h2>
      <p class="text-sm text-gray-300">
        One JSON file with everything in the database: every item with all of its details (episodes, trophies,
        screenshots, ratings, dates…) and the app's internal data. Keep it somewhere other than the server.
      </p>
      <div class="flex flex-wrap items-center gap-3">
        <button
          type="button"
          on:click={downloadBackup}
          disabled={exporting}
          class="rounded-lg bg-blue-600 px-4 py-2.5 font-semibold hover:bg-blue-500 disabled:opacity-60"
        >{exporting ? "Preparing…" : "Download backup"}</button>
        {#if lastExport}
          <span class="text-xs text-gray-400">Last downloaded on this device: {formatTimestamp(lastExport)}</span>
        {/if}
      </div>
    </section>

    <!-- Import -->
    <section class="rounded-xl bg-gray-800 p-4 sm:p-6 space-y-4" aria-labelledby="import-h">
      <h2 id="import-h" class="text-lg font-semibold">Restore from a backup</h2>

      <label class="block">
        <span class="sr-only">Backup file</span>
        <input
          type="file"
          accept=".json,application/json"
          on:change={onFile}
          class="block w-full text-sm text-gray-300 file:mr-3 file:rounded-lg file:border-0 file:bg-gray-700 file:px-4 file:py-2.5 file:font-semibold file:text-gray-100 hover:file:bg-gray-600"
        />
      </label>

      {#if fileError}
        <p class="text-sm text-red-400" role="alert">{fileError}</p>
      {/if}

      {#if summary}
        <div class="rounded-lg bg-gray-900/60 p-3 text-sm">
          <p class="mb-2 text-gray-300">
            Backup from <strong>{formatTimestamp(summary.exportedAt) || "an unknown date"}</strong>, {summary.total} records:
          </p>
          <ul class="grid grid-cols-1 min-[420px]:grid-cols-2 gap-x-4 gap-y-0.5 text-gray-400">
            {#each summary.counts as [name, count]}
              <li class="flex justify-between gap-2"><span>{label(name)}</span><span class="tabular-nums text-gray-200">{count}</span></li>
            {/each}
          </ul>
        </div>

        <fieldset class="space-y-2">
          <legend class="mb-1 text-sm font-semibold">How to restore</legend>
          <label class="flex gap-3 rounded-lg border p-3 {mode === 'replace' ? 'border-blue-500 bg-blue-500/10' : 'border-gray-700'}">
            <input type="radio" bind:group={mode} value="replace" class="mt-1" />
            <span class="text-sm"><strong>Replace</strong> (for a dead or broken database)<br />
              <span class="text-gray-400">Your library becomes exactly what's in the file. Anything added after the backup is removed.</span></span>
          </label>
          <label class="flex gap-3 rounded-lg border p-3 {mode === 'merge' ? 'border-blue-500 bg-blue-500/10' : 'border-gray-700'}">
            <input type="radio" bind:group={mode} value="merge" class="mt-1" />
            <span class="text-sm"><strong>Merge</strong><br />
              <span class="text-gray-400">Brings back what's missing and overwrites items that are in both; keeps anything added since.</span></span>
          </label>
        </fieldset>

        <label class="flex items-center gap-2 text-sm">
          <input type="checkbox" bind:checked={safetyCopy} />
          Download a backup of the current data first
        </label>

        <button
          type="button"
          on:click={restore}
          disabled={restoring}
          class="w-full sm:w-auto rounded-lg px-4 py-2.5 font-semibold disabled:opacity-60 {mode === 'replace' ? 'bg-red-600 hover:bg-red-500' : 'bg-blue-600 hover:bg-blue-500'}"
        >{restoring ? "Restoring…" : mode === "replace" ? "Replace library with this backup" : "Merge this backup"}</button>
      {/if}

      {#if result}
        <div class="rounded-lg border border-green-700 bg-green-900/30 p-3 text-sm" role="status">
          <p class="mb-1 font-semibold text-green-300">Restore complete</p>
          <ul class="text-gray-300">
            {#each Object.entries(result.collections) as [name, r]}
              <li>{label(name)}: {describe(r)}</li>
            {/each}
          </ul>
          <a href="/" data-sveltekit-reload class="mt-2 inline-block text-blue-400 hover:underline">Go to your library →</a>
        </div>
      {/if}
    </section>
  </div>
</main>
