<script lang="ts">
  import { rateFor } from "../core/invoicing";
  import { matchKeys, nameCollisions } from "../core/matching";
  import { ITEM_KIND_LABELS, type VaultData } from "../core/models";
  import { normalizeName } from "../core/patterns";
  import ClientForm from "./ClientForm.svelte";

  let { data }: { data: VaultData } = $props();
  const billing = $derived(data.settings.billing);
  const collisions = $derived(nameCollisions(data.clients));

  let search = $state("");
  let archived = $state(false);
  const shown = $derived.by(() => {
    const query = normalizeName(search);
    return data.clients
      .filter((item) => archived || !item.archived)
      .filter((item) => [...matchKeys(item), item.email.toLowerCase()].some((value) => value.includes(query)))
      .sort((a, b) => a.display_name.localeCompare(b.display_name));
  });
</script>

<h1>Clients</h1>
{#if collisions.length}
  <p class="notice">
    {`Shared names, which the Inbox will ask you about:\n${collisions.map(([name, clients]) => `${name}: ${clients.join(", ")}`).join("\n")}`}
  </p>
{/if}

<details open={!data.clients.length}>
  <summary>Add a client</summary>
  <ClientForm client={null} {billing} />
</details>

{#if data.clients.length}
  <div class="columns">
    <label>Search <input type="search" bind:value={search} placeholder="Name, nickname or email" /></label>
    <label class="check"><input type="checkbox" bind:checked={archived} /> Show archived clients</label>
  </div>
{/if}

{#each shown as client (client.id)}
  <details>
    <summary>
      {client.display_name} · {ITEM_KIND_LABELS[client.default_item_kind]} ·
      {rateFor(client, client.default_item_kind, billing)}
      {billing.currency}{client.billing_address ? "" : " · no billing address"}{client.archived ? " · archived" : ""}
    </summary>
    {#key client.updated_at}<ClientForm {client} {billing} />{/key}
  </details>
{/each}
