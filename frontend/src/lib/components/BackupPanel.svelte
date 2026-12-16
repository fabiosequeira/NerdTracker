<script lang="ts">
  // Export / import, for either your own library (everyone) or the entire database (admins).
  // File formats: backend/app/routes/library.py and backend/app/routes/backup.py.
  import { onMount } from "svelte";
  import { goto } from "$app/navigation";
  import { apiFetch, clearListCache, errorMessage } from "$lib/api";
  import { me, forgetSession } from "$lib/auth";
  import { formatTimestamp } from "$lib/media";
  import { toast } from "$lib/toast";

  export let scope: "library" | "database";

  const CONFIG = {
    library: {
      exportPath: "/library/export", importPath: "/library/import", format: "nerdtracker-library", section: "items",
      fileLabel: "library", defaultMode: "merge" as const,
      exportText: "Every item in your library with all of its details (ratings, notes, dates, episodes, trophies…), as one JSON file. Only your library: nobody else's.",
      replace: "Your library becomes exactly what's in the file. Items you added after it was made are removed.",
      merge: "Adds what's missing and updates items you already have; keeps anything added since.",
    },
    database: {
      exportPath: "/backup/export", importPath: "/backup/import", format: "nerdtracker-backup", section: "collections",
      fileLabel: "database", defaultMode: "replace" as const,
      exportText: "Everything: all users (accounts and passwords stay as they are), profile pictures and every user's library. Use this to rebuild a dead database. Login sessions aren't included.",
      replace: "The database becomes exactly what's in the file, for every user. Anything added after it was made is removed.",
      merge: "Brings back what's missing and overwrites records that are in both; keeps anything added since.",
    },
  }[scope];

  const NAMES: Record<string, string> = {
    movies: "Movies", shows: "Shows", anime: "Anime", games: "Games", comics: "Comics", manga: "Manga",
    books: "Books", audiobooks: "Audiobooks", users: "Users", avatars: "Profile pictures",
    catalog_keys: "Book/audiobook identifiers (internal)",
  };
  const label = (name: string) => NAMES[name] ?? name;
  const storageKey = () => `nt:lastExport:${scope}:${$me?.id ?? ""}`;

  // --- export ---------------------------------------------------------------------------------
  let exporting = false;
  let lastExport = "";
  onMount(() => {
    try { lastExport = localStorage.getItem(storageKey()) ?? ""; } catch { /* storage unavailable */ }
  });

  async function download(): Promise<boolean> {
    exporting = true;
    try {
      const res = await apiFetch(CONFIG.exportPath, { cache: "no-store" });
      if (!res.ok) throw new Error(await errorMessage(res, `Download failed (${res.status})`));
      const blob = await res.blob();
      const stamp = new Date().toISOString().slice(0, 16).replace("T", "-").replace(":", "");
      const who = scope === "library" ? `${$me?.username ?? "my"}-` : "";
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = `nerdtracker-${who}${CONFIG.fileLabel}-${stamp}.json`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(a.href), 10_000);
      lastExport = new Date().toISOString();
      try { localStorage.setItem(storageKey(), lastExport); } catch { /* storage unavailable */ }
      return true;
    } catch (err) {
      toast((err as Error).message || "Couldn't download. Is the server reachable?", "error");
      return false;
    } finally {
      exporting = false;
    }
  }

  // --- import ---------------------------------------------------------------------------------
  type Summary = { exportedAt: string; who: string; counts: [string, number][]; total: number };
  let file: File | null = null;
  let input: HTMLInputElement;
  let summary: Summary | null = null;
  let fileError = "";
  let mode: "replace" | "merge" = CONFIG.defaultMode;
  let safetyCopy = true;
  let busy = false;
  let result: Record<string, Record<string, number>> | null = null;

  async function onFile() {
    file = input.files?.[0] ?? null;
    summary = null;
    fileError = "";
    result = null;
    if (!file) return;
    try {
      const data = JSON.parse(await file.text());
      if (scope === "library" && data?.format === "nerdtracker-backup")
        throw new Error("That's a full database backup. Restore it under “Entire database”.");
      if (scope === "database" && data?.format === "nerdtracker-library")
        throw new Error("That's one user's library file. Import it under “Your library”.");
      if (data?.format !== CONFIG.format) throw new Error("This isn't a NerdTracker backup file.");
      const section = data[CONFIG.section];
      if (typeof section !== "object" || !section) throw new Error("The file has no data in it.");
      const counts = Object.entries(section as Record<string, unknown[]>)
        .map(([name, docs]) => [name, Array.isArray(docs) ? docs.length : 0] as [string, number])
        .filter(([, n]) => n > 0 || scope === "database");
      summary = { exportedAt: data.exported_at ?? "", who: data.username ?? "", counts, total: counts.reduce((n, [, c]) => n + c, 0) };
    } catch (err) {
      fileError = err instanceof SyntaxError ? "That file isn't valid JSON." : (err as Error).message;
    }
  }

  async function restore() {
    if (!file || !summary) return;
    const what = scope === "library"
      ? mode === "replace" ? "Replace your whole library with this file?" : "Merge this file into your library?"
      : mode === "replace" ? "Replace the ENTIRE database (every user) with this backup?" : "Merge this backup into the database?";
    if (!confirm(what)) return;

    busy = true;
    try {
      if (safetyCopy && !(await download())) return; // no safety copy, no restore
      const res = await apiFetch(`${CONFIG.importPath}?mode=${mode}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: file,
      });
      if (!res.ok) throw new Error(await errorMessage(res, `Import failed (${res.status})`));
      const body = await res.json();
      clearListCache();
      if (body.relogin) {
        forgetSession();
        toast("Database restored. Log in with an account from the backup.", "success", 8000);
        goto("/login", { replaceState: true });
        return;
      }
      result = scope === "library" ? body.items : body.collections;
      toast(scope === "library" ? "Library imported" : "Database restored", "success");
      file = null;
      summary = null;
      input.value = "";
    } catch (err) {
      toast((err as Error).message || "Import failed.", "error");
    } finally {
      busy = false;
    }
  }

  function describe(r: Record<string, number>) {
    if ("restored" in r) return `${r.restored} restored`;
    if ("added" in r && "updated" in r) return `${r.added} added, ${r.updated} updated`;
    return `${r.added ?? 0} added, ${r.updated ?? 0} updated`;
  }
</script>

<div class="space-y-5">
  <div class="space-y-3">
    <p class="text-sm text-gray-300">{CONFIG.exportText}</p>
    <div class="flex flex-wrap items-center gap-3">
      <button type="button" on:click={download} disabled={exporting}
        class="rounded-lg bg-blue-600 px-4 py-2.5 font-semibold hover:bg-blue-500 disabled:opacity-60">
        {exporting ? "Preparing…" : scope === "library" ? "Export my library" : "Download full backup"}
      </button>
      {#if lastExport}
        <span class="text-xs text-gray-400">Last downloaded on this device: {formatTimestamp(lastExport)}</span>
      {/if}
    </div>
  </div>

  <div class="space-y-3 border-t border-gray-700 pt-4">
    <p class="text-sm font-semibold">{scope === "library" ? "Import into my library" : "Restore the database"}</p>
    <label class="block">
      <span class="sr-only">{scope === "library" ? "Library file" : "Backup file"}</span>
      <input bind:this={input} type="file" accept=".json,application/json" on:change={onFile}
        class="block w-full text-sm text-gray-300 file:mr-3 file:rounded-lg file:border-0 file:bg-gray-700 file:px-4 file:py-2.5 file:font-semibold file:text-gray-100 hover:file:bg-gray-600" />
    </label>

    {#if fileError}<p class="text-sm text-red-400" role="alert">{fileError}</p>{/if}

    {#if summary}
      <div class="rounded-lg bg-gray-900/60 p-3 text-sm">
        <p class="mb-2 text-gray-300">
          {#if summary.who}@{summary.who}'s library, from{:else}Backup from{/if}
          <strong>{formatTimestamp(summary.exportedAt) || "an unknown date"}</strong>, {summary.total} records:
        </p>
        <ul class="grid grid-cols-1 gap-x-4 gap-y-0.5 text-gray-400 min-[420px]:grid-cols-2">
          {#each summary.counts as [name, count]}
            <li class="flex justify-between gap-2"><span>{label(name)}</span><span class="tabular-nums text-gray-200">{count}</span></li>
          {/each}
        </ul>
      </div>

      <fieldset class="space-y-2">
        <legend class="mb-1 text-sm font-semibold">How</legend>
        {#each scope === "library" ? ["merge", "replace"] : ["replace", "merge"] as m}
          <label class="flex gap-3 rounded-lg border p-3 {mode === m ? 'border-blue-500 bg-blue-500/10' : 'border-gray-700'}">
            <input type="radio" bind:group={mode} value={m} class="mt-1" />
            <span class="text-sm"><strong>{m === "replace" ? "Replace" : "Merge"}</strong><br />
              <span class="text-gray-400">{m === "replace" ? CONFIG.replace : CONFIG.merge}</span></span>
          </label>
        {/each}
      </fieldset>

      <label class="flex items-center gap-2 text-sm">
        <input type="checkbox" bind:checked={safetyCopy} />
        Download a copy of the current {scope === "library" ? "library" : "database"} first
      </label>

      <button type="button" on:click={restore} disabled={busy}
        class="w-full rounded-lg px-4 py-2.5 font-semibold disabled:opacity-60 sm:w-auto {mode === 'replace' ? 'bg-red-600 hover:bg-red-500' : 'bg-blue-600 hover:bg-blue-500'}">
        {busy ? "Working…" : mode === "replace" ? (scope === "library" ? "Replace my library" : "Replace the entire database") : "Merge"}
      </button>
    {/if}

    {#if result}
      <div class="rounded-lg border border-green-700 bg-green-900/30 p-3 text-sm" role="status">
        <p class="mb-1 font-semibold text-green-300">Done</p>
        <ul class="text-gray-300">
          {#each Object.entries(result) as [name, r]}<li>{label(name)}: {describe(r)}</li>{:else}<li>Nothing to import.</li>{/each}
        </ul>
        <a href="/" class="mt-2 inline-block text-blue-400 hover:underline">Go to your library →</a>
      </div>
    {/if}
  </div>
</div>
