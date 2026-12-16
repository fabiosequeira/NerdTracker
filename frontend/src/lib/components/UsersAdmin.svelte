<script lang="ts">
  // Admin: create users, reset passwords, make admin, delete. The server enforces every rule
  // (owner can't be demoted/deleted, no changing yourself); the UI just doesn't offer those buttons.
  import { onMount } from "svelte";
  import { apiFetch, errorMessage } from "$lib/api";
  import { me } from "$lib/auth";
  import { toast } from "$lib/toast";
  import Avatar from "./Avatar.svelte";

  type Row = { id: string; username: string; display_name: string; is_admin: boolean; is_owner: boolean;
               avatar_url: string | null; created_at: string; items: number };

  let users: Row[] = [];
  let loading = true;
  let loadError = "";

  async function load() {
    loading = true;
    try {
      const res = await apiFetch("/users/");
      if (!res.ok) throw new Error(await errorMessage(res, "Couldn't load users."));
      users = await res.json();
      loadError = "";
    } catch (err) {
      loadError = (err as Error).message;
    } finally {
      loading = false;
    }
  }
  onMount(load);

  // --- create ---------------------------------------------------------------------------------
  let nu = { username: "", display_name: "", password: "", is_admin: false };
  let creating = false;
  let createError = "";

  async function create(e: SubmitEvent) {
    e.preventDefault();
    creating = true;
    createError = "";
    try {
      const res = await apiFetch("/users/", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...nu, display_name: nu.display_name.trim() || null }),
      });
      if (!res.ok) throw new Error(await errorMessage(res, "Couldn't create the user."));
      const row: Row = await res.json();
      users = [...users, row];
      toast(`Created @${row.username}. Give them their password.`, "success", 6000);
      nu = { username: "", display_name: "", password: "", is_admin: false };
    } catch (err) {
      createError = (err as Error).message;
    } finally {
      creating = false;
    }
  }

  // --- per-user actions -----------------------------------------------------------------------
  let resetFor: string | null = null;
  let resetPassword = "";
  let working: string | null = null;

  async function act(row: Row, req: () => Promise<Response>, okMsg: string, fail: string) {
    working = row.id;
    try {
      const res = await req();
      if (!res.ok) throw new Error(await errorMessage(res, fail));
      toast(okMsg, "success");
      return res;
    } catch (err) {
      toast((err as Error).message, "error");
      return null;
    } finally {
      working = null;
    }
  }

  async function toggleAdmin(row: Row) {
    const make = !row.is_admin;
    if (!confirm(make ? `Make @${row.username} an admin? They'll be able to manage users and the whole database.` : `Remove @${row.username}'s admin rights?`)) return;
    const res = await act(row, () => apiFetch(`/users/${row.id}`, {
      method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ is_admin: make }),
    }), make ? `@${row.username} is now an admin` : `@${row.username} is no longer an admin`, "Couldn't change admin rights.");
    if (res) { const updated = await res.json(); users = users.map((u) => (u.id === row.id ? updated : u)); }
  }

  async function submitReset(row: Row, e: SubmitEvent) {
    e.preventDefault();
    const res = await act(row, () => apiFetch(`/users/${row.id}/password`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ password: resetPassword }),
    }), `New password set for @${row.username}. They've been logged out everywhere.`, "Couldn't reset the password.");
    if (res) { resetFor = null; resetPassword = ""; }
  }

  async function remove(row: Row) {
    const typed = prompt(`This deletes @${row.username} and their whole library (${row.items} items). It can't be undone.\n\nType the username to confirm:`);
    if (typed === null) return;
    if (typed.trim().toLowerCase() !== row.username) { toast("The username didn't match. Nothing was deleted.", "info"); return; }
    const res = await act(row, () => apiFetch(`/users/${row.id}`, { method: "DELETE" }), `Deleted @${row.username}`, "Couldn't delete the user.");
    if (res) users = users.filter((u) => u.id !== row.id);
  }
</script>

<div class="space-y-6">
  {#if loading && !users.length}
    <p class="text-sm text-gray-400">Loading users…</p>
  {:else if loadError}
    <p class="text-sm text-red-400" role="alert">{loadError}</p>
  {:else}
    <ul class="divide-y divide-gray-700 overflow-hidden rounded-lg border border-gray-700">
      {#each users as row (row.id)}
        {@const self = row.id === $me?.id}
        <li class="space-y-3 bg-gray-900/40 p-3">
          <div class="flex items-center gap-3">
            <Avatar user={self && $me ? { ...row, ...$me } : row} size="h-10 w-10 text-sm" />
            <div class="min-w-0 flex-1">
              <p class="flex flex-wrap items-center gap-x-2 gap-y-1 font-semibold">
                <span class="truncate">{self && $me ? $me.display_name : row.display_name}</span>
                {#if row.is_owner}<span class="rounded bg-amber-500/20 px-1.5 py-0.5 text-[11px] font-semibold text-amber-300">OWNER</span>
                {:else if row.is_admin}<span class="rounded bg-blue-500/20 px-1.5 py-0.5 text-[11px] font-semibold text-blue-300">ADMIN</span>{/if}
                {#if self}<span class="text-xs font-normal text-gray-500">(you)</span>{/if}
              </p>
              <p class="truncate text-xs text-gray-400">@{row.username} · {row.items} item{row.items === 1 ? "" : "s"}</p>
            </div>
          </div>
          {#if !self}
            <div class="flex flex-wrap gap-2 text-sm">
              {#if !(row.is_owner && !$me?.is_owner)}
                <button type="button" disabled={working === row.id} on:click={() => { resetFor = resetFor === row.id ? null : row.id; resetPassword = ""; }}
                  class="rounded-lg bg-gray-700 px-3 py-1.5 hover:bg-gray-600 disabled:opacity-50">Reset password</button>
              {/if}
              {#if !row.is_owner}
                <button type="button" disabled={working === row.id} on:click={() => toggleAdmin(row)}
                  class="rounded-lg bg-gray-700 px-3 py-1.5 hover:bg-gray-600 disabled:opacity-50">{row.is_admin ? "Remove admin" : "Make admin"}</button>
                <button type="button" disabled={working === row.id} on:click={() => remove(row)}
                  class="rounded-lg bg-red-900/60 px-3 py-1.5 text-red-200 hover:bg-red-700 disabled:opacity-50">Delete</button>
              {/if}
            </div>
            {#if resetFor === row.id}
              <form on:submit={(e) => submitReset(row, e)} class="flex flex-wrap gap-2">
                <input type="password" bind:value={resetPassword} minlength="8" required autocomplete="new-password"
                  placeholder="New password (8+ characters)" aria-label="New password for {row.username}"
                  class="min-w-0 flex-1 rounded-lg border border-gray-700 bg-gray-900 px-3 py-2 text-base sm:text-sm" />
                <button type="submit" disabled={working === row.id} class="rounded-lg bg-blue-600 px-3 py-2 text-sm font-semibold hover:bg-blue-500 disabled:opacity-50">Set password</button>
              </form>
            {/if}
          {/if}
        </li>
      {/each}
    </ul>
  {/if}

  <form on:submit={create} class="space-y-3 rounded-lg border border-gray-700 p-3 sm:p-4">
    <p class="font-semibold">Create a user</p>
    <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
      <label class="block text-sm">
        <span class="mb-1 block text-gray-300">Username</span>
        <input bind:value={nu.username} required minlength="3" maxlength="32" autocapitalize="none" spellcheck="false" autocomplete="off"
          class="w-full rounded-lg border border-gray-700 bg-gray-900 px-3 py-2 text-base sm:text-sm" />
      </label>
      <label class="block text-sm">
        <span class="mb-1 block text-gray-300">Display name <span class="text-gray-500">(optional)</span></span>
        <input bind:value={nu.display_name} maxlength="60" class="w-full rounded-lg border border-gray-700 bg-gray-900 px-3 py-2 text-base sm:text-sm" />
      </label>
      <label class="block text-sm sm:col-span-2">
        <span class="mb-1 block text-gray-300">Password <span class="text-gray-500">(they can change it in their settings)</span></span>
        <input bind:value={nu.password} type="password" required minlength="8" autocomplete="new-password"
          class="w-full rounded-lg border border-gray-700 bg-gray-900 px-3 py-2 text-base sm:text-sm" />
      </label>
    </div>
    <label class="flex items-center gap-2 text-sm">
      <input type="checkbox" bind:checked={nu.is_admin} /> Admin (can manage users and the whole database)
    </label>
    {#if createError}<p class="text-sm text-red-400" role="alert">{createError}</p>{/if}
    <button type="submit" disabled={creating} class="rounded-lg bg-blue-600 px-4 py-2.5 font-semibold hover:bg-blue-500 disabled:opacity-60">
      {creating ? "Creating…" : "Create user"}
    </button>
  </form>
</div>
