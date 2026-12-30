<script lang="ts">
  import { onMount } from "svelte";
  import { assertVaultFile, MIN_PASSPHRASE_LENGTH } from "../core/crypto";
  import { loadStoredVault, type StoredVault } from "../platform/storage";
  import { session } from "../session.svelte";

  let stored = $state.raw<StoredVault | null>(null);
  let loaded = $state(false);
  let restoring = $state(false);
  let passphrase = $state("");
  let confirmation = $state("");
  let files = $state<FileList>();
  let replace = $state(false);

  onMount(() =>
    session.attempt(async () => {
      stored = await loadStoredVault();
      loaded = true;
    }),
  );

  const mode = $derived(restoring ? "restore" : stored ? "unlock" : "create");
  const TITLES = { restore: "Open a vault file", unlock: "Unlock your vault", create: "Create your vault" };

  async function submit(event: SubmitEvent) {
    event.preventDefault();
    await session.attempt(async () => {
      if (mode === "create") {
        if (passphrase !== confirmation) throw new Error("The passphrases do not match.");
        await session.create(passphrase);
      } else if (mode === "restore") {
        const file = files?.[0];
        if (!file) throw new Error("Choose a vault file first.");
        const content = new Uint8Array(await file.arrayBuffer());
        assertVaultFile(content);
        await session.restore(content, passphrase);
      } else {
        // Another tab may have saved since this page was opened.
        stored = await loadStoredVault();
        if (!stored) throw new Error("The vault is no longer in this browser.");
        await session.unlock(stored, passphrase);
      }
      // Ask the browser not to clear the vault when disk space runs low.
      void navigator.storage?.persist?.();
    });
    passphrase = confirmation = "";
  }

  function toggleRestore() {
    restoring = !restoring;
    session.message = null;
  }
</script>

<div class="narrow stack">
  <h1>🐰 BunnyPsych</h1>
  <p class="muted">Invoicing for a private practice. Your data is encrypted and stays in this browser.</p>
  {#if session.message}
    <p class="notice bad" role="alert">{session.message.text}</p>
  {/if}
  {#if loaded}
    <form class="panel stack" onsubmit={submit}>
      <h2>{TITLES[mode]}</h2>
      {#if mode === "restore"}
        <label>Vault file (.bpv) <input type="file" accept=".bpv" bind:files required /></label>
        {#if stored}
          <label class="check">
            <input type="checkbox" bind:checked={replace} required />
            Permanently replace the vault in this browser
          </label>
        {/if}
      {:else if mode === "create"}
        <p class="muted">
          Use at least {MIN_PASSPHRASE_LENGTH} characters and store it somewhere safe. If you lose it, nobody can
          recover your data.
        </p>
      {/if}
      <label>
        Passphrase
        <input
          type="password"
          bind:value={passphrase}
          autocomplete={mode === "create" ? "new-password" : "current-password"}
          required
        />
      </label>
      {#if mode === "create"}
        <label>
          Confirm passphrase
          <input type="password" bind:value={confirmation} autocomplete="new-password" required />
        </label>
      {/if}
      <button class="primary" disabled={session.busy}>
        {session.busy ? "Working…" : { restore: "Open vault", unlock: "Unlock", create: "Create vault" }[mode]}
      </button>
    </form>
    <button onclick={toggleRestore}>{restoring ? "Back" : "Open a vault file or backup"}</button>
  {/if}
</div>
