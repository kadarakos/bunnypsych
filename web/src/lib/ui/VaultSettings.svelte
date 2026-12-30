<script lang="ts">
  import { MIN_PASSPHRASE_LENGTH } from "../core/crypto";
  import type { VaultData } from "../core/models";
  import { session } from "../session.svelte";
  import { plural } from "./format";

  let { data }: { data: VaultData } = $props();
  let passphrase = $state("");
  let confirmation = $state("");

  function change(event: SubmitEvent) {
    event.preventDefault();
    return session.attempt(async () => {
      if (passphrase !== confirmation) throw new Error("The passphrases do not match.");
      await session.changePassphrase(passphrase);
      passphrase = confirmation = "";
      return "Passphrase changed. Older backups still need the old one.";
    });
  }
</script>

<section class="panel stack">
  <h2>Backup</h2>
  <p>
    {plural(data.clients.length, "client")}, {plural(data.appointments.length, "session")} and
    {plural(data.invoices.length, "invoice")}, stored only in this browser.
    {session.lastBackup ? `Last backup: ${session.lastBackup}.` : "No backup yet."}
  </p>
  <p class="muted">
    The backup is encrypted with your passphrase. Open it in another browser to move or restore your data.
  </p>
  <div><button class="primary" onclick={() => session.attempt(() => session.backup())}>Download backup</button></div>
</section>

<form class="panel stack" onsubmit={change}>
  <h2>Change passphrase</h2>
  <div class="columns">
    <label>
      New passphrase (at least {MIN_PASSPHRASE_LENGTH} characters)
      <input type="password" bind:value={passphrase} autocomplete="new-password" required />
    </label>
    <label>
      Confirm new passphrase
      <input type="password" bind:value={confirmation} autocomplete="new-password" required />
    </label>
  </div>
  <div><button class="primary" disabled={session.busy}>Change passphrase</button></div>
</form>

<details>
  <summary>Recent activity</summary>
  <div class="scroll">
    <table>
      <tbody>
        {#each data.activity.slice(-20).reverse() as entry (entry.id)}
          <tr><td>{entry.at.slice(0, 16).replace("T", " ")} UTC</td><td>{entry.action}</td><td>{entry.detail}</td></tr>
        {/each}
      </tbody>
    </table>
  </div>
</details>
