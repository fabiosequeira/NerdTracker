<script lang="ts">
  import { apiFetch, errorMessage } from "$lib/api";
  import { me } from "$lib/auth";
  import { backToLibrary } from "$lib/nav";
  import { toast } from "$lib/toast";
  import Avatar from "$lib/components/Avatar.svelte";
  import BackupPanel from "$lib/components/BackupPanel.svelte";
  import ConnectionsPanel from "$lib/components/ConnectionsPanel.svelte";
  import LibraryTabsPanel from "$lib/components/LibraryTabsPanel.svelte";
  import UsersAdmin from "$lib/components/UsersAdmin.svelte";

  const MAX_AVATAR = 2 * 1024 * 1024;

  // --- profile picture ------------------------------------------------------------------------
  let picInput: HTMLInputElement;
  let picBusy = false;
  let picError = "";

  async function uploadPicture() {
    const file = picInput.files?.[0];
    picInput.value = "";
    picError = "";
    if (!file) return;
    if (file.size > MAX_AVATAR) {
      picError = `That picture is ${(file.size / 1024 / 1024).toFixed(1)} MB. The limit is 2 MB.`;
      return;
    }
    picBusy = true;
    try {
      const res = await apiFetch("/auth/me/avatar", {
        method: "PUT", headers: { "Content-Type": file.type || "application/octet-stream" }, body: file,
      });
      if (!res.ok) throw new Error(await errorMessage(res, "Couldn't upload the picture."));
      me.set(await res.json());
      toast("Profile picture updated", "success");
    } catch (err) {
      picError = (err as Error).message;
    } finally {
      picBusy = false;
    }
  }

  async function removePicture() {
    picBusy = true;
    try {
      const res = await apiFetch("/auth/me/avatar", { method: "DELETE" });
      if (!res.ok) throw new Error(await errorMessage(res, "Couldn't remove the picture."));
      me.set(await res.json());
    } catch (err) {
      toast((err as Error).message, "error");
    } finally {
      picBusy = false;
    }
  }

  // --- display name ---------------------------------------------------------------------------
  let displayName = $me?.display_name ?? "";
  let nameBusy = false;
  async function saveName(e: SubmitEvent) {
    e.preventDefault();
    nameBusy = true;
    try {
      const res = await apiFetch("/auth/me", {
        method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ display_name: displayName }),
      });
      if (!res.ok) throw new Error(await errorMessage(res, "Couldn't save your name."));
      me.set(await res.json());
      displayName = $me?.display_name ?? displayName;
      toast("Name saved", "success");
    } catch (err) {
      toast((err as Error).message, "error");
    } finally {
      nameBusy = false;
    }
  }

  // --- password -------------------------------------------------------------------------------
  let pw = { current: "", next: "", again: "" };
  let pwBusy = false;
  let pwError = "";
  async function changePassword(e: SubmitEvent) {
    e.preventDefault();
    pwError = "";
    if (pw.next !== pw.again) { pwError = "The new passwords don't match."; return; }
    pwBusy = true;
    try {
      const res = await apiFetch("/auth/me/password", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ current_password: pw.current, new_password: pw.next }),
      });
      if (!res.ok) throw new Error(await errorMessage(res, "Couldn't change the password."));
      pw = { current: "", next: "", again: "" };
      toast("Password changed. Your other devices were logged out.", "success", 6000);
    } catch (err) {
      pwError = (err as Error).message;
    } finally {
      pwBusy = false;
    }
  }

  const card = "rounded-xl bg-gray-800 p-4 sm:p-6 space-y-4 scroll-mt-4";
  const field = "w-full rounded-lg border border-gray-700 bg-gray-900 px-3 py-2 text-base sm:text-sm focus:outline-none focus:ring-2 focus:ring-blue-400";
</script>

<svelte:head><title>Settings · NerdTracker</title></svelte:head>

<main class="min-h-screen bg-gray-900 text-gray-100">
  <div class="mx-auto max-w-2xl space-y-6 px-4 py-5 sm:py-10">
    <div class="pr-14">
      <a href="/" on:click={backToLibrary} class="inline-flex py-2 text-sm text-blue-400 hover:underline">← Back to NerdTracker</a>
      <h1 class="text-2xl font-bold text-blue-400 sm:text-3xl">Settings</h1>
    </div>

    {#if $me}
      <!-- Profile -->
      <section class={card} aria-labelledby="profile-h">
        <h2 id="profile-h" class="text-lg font-semibold">Profile</h2>
        <div class="flex items-center gap-4">
          <Avatar user={$me} size="h-24 w-24 text-2xl" />
          <div class="space-y-2">
            <div class="flex flex-wrap gap-2">
              <label class="cursor-pointer rounded-lg bg-gray-700 px-3 py-2 text-sm font-semibold hover:bg-gray-600 {picBusy ? 'pointer-events-none opacity-60' : ''}">
                {picBusy ? "Uploading…" : $me.avatar_url ? "Change picture" : "Upload picture"}
                <input bind:this={picInput} type="file" accept="image/jpeg,image/png,image/webp,image/gif" class="sr-only" on:change={uploadPicture} disabled={picBusy} />
              </label>
              {#if $me.avatar_url}
                <button type="button" on:click={removePicture} disabled={picBusy} class="rounded-lg px-3 py-2 text-sm text-gray-300 hover:bg-gray-700 disabled:opacity-60">Remove</button>
              {/if}
            </div>
            <p class="text-xs text-gray-400">JPEG, PNG, WebP or GIF, up to 2 MB. It's cropped to a circle automatically.</p>
          </div>
        </div>
        {#if picError}<p class="text-sm text-red-400" role="alert">{picError}</p>{/if}

        <form on:submit={saveName} class="flex flex-wrap items-end gap-2">
          <label class="block min-w-0 flex-1 text-sm">
            <span class="mb-1 block text-gray-300">Display name</span>
            <input bind:value={displayName} maxlength="60" required class={field} />
          </label>
          <button type="submit" disabled={nameBusy || !displayName.trim() || displayName.trim() === $me.display_name}
            class="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold hover:bg-blue-500 disabled:opacity-50">Save</button>
        </form>
        <p class="text-xs text-gray-500">Username: @{$me.username}{$me.is_owner ? " · owner" : $me.is_admin ? " · admin" : ""}</p>
      </section>

      <!-- Library tabs -->
      <section id="tabs" class={card} aria-labelledby="tabs-h">
        <h2 id="tabs-h" class="text-lg font-semibold">Library tabs</h2>
        <LibraryTabsPanel />
      </section>

      <!-- Connected accounts -->
      <section id="accounts" class={card} aria-labelledby="accounts-h">
        <h2 id="accounts-h" class="text-lg font-semibold">Game accounts</h2>
        <ConnectionsPanel />
      </section>

      <!-- Password -->
      <section class={card} aria-labelledby="pw-h">
        <h2 id="pw-h" class="text-lg font-semibold">Password</h2>
        <form on:submit={changePassword} class="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <input type="text" name="username" value={$me.username} autocomplete="username" class="hidden" readonly />
          <label class="block text-sm sm:col-span-2">
            <span class="mb-1 block text-gray-300">Current password</span>
            <input bind:value={pw.current} type="password" required autocomplete="current-password" class={field} />
          </label>
          <label class="block text-sm">
            <span class="mb-1 block text-gray-300">New password</span>
            <input bind:value={pw.next} type="password" required minlength="8" autocomplete="new-password" class={field} />
          </label>
          <label class="block text-sm">
            <span class="mb-1 block text-gray-300">New password again</span>
            <input bind:value={pw.again} type="password" required minlength="8" autocomplete="new-password" class={field} />
          </label>
          {#if pwError}<p class="text-sm text-red-400 sm:col-span-2" role="alert">{pwError}</p>{/if}
          <div class="sm:col-span-2">
            <button type="submit" disabled={pwBusy} class="rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold hover:bg-blue-500 disabled:opacity-60">
              {pwBusy ? "Saving…" : "Change password"}
            </button>
          </div>
        </form>
      </section>

      <!-- Own library -->
      <section id="backup" class={card} aria-labelledby="lib-h">
        <h2 id="lib-h" class="text-lg font-semibold">Your library: export &amp; import</h2>
        <BackupPanel scope="library" />
      </section>

      {#if $me.is_admin}
        <section id="users" class={card} aria-labelledby="users-h">
          <h2 id="users-h" class="text-lg font-semibold">Users <span class="ml-1 align-middle text-xs font-normal text-gray-400">admin</span></h2>
          <UsersAdmin />
        </section>

        <section id="database" class={card} aria-labelledby="db-h">
          <h2 id="db-h" class="text-lg font-semibold">Entire database <span class="ml-1 align-middle text-xs font-normal text-gray-400">admin</span></h2>
          <BackupPanel scope="database" />
        </section>
      {/if}
    {/if}
  </div>
</main>
