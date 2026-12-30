<script lang="ts">
  import { untrack } from "svelte";
  import { utcNow } from "../core/dates";
  import { Client, ITEM_KIND_LABELS, type BillingSettings } from "../core/models";
  import { session } from "../session.svelte";
  import { amountInput, toLines } from "./format";

  let { client, billing }: { client: Client | null; billing: BillingSettings } = $props();

  const initial = () => ({
    display_name: client?.display_name ?? "",
    invoice_name: client?.invoice_name ?? "",
    email: client?.email ?? "",
    tax_id: client?.tax_id ?? "",
    billing_address: client?.billing_address ?? "",
    aliases: client?.aliases.join("\n") ?? "",
    default_item_kind: client?.default_item_kind ?? billing.default_item_kind,
    full_rate: client?.full_rate ?? "",
    sliding_scale_rate: client?.sliding_scale_rate ?? "",
    notes: client?.notes ?? "",
  });
  let form = $state(untrack(initial));

  async function save(event: SubmitEvent) {
    event.preventDefault();
    const saved = await session.attempt(async () => {
      const value = Client.parse({
        ...client,
        ...form,
        aliases: toLines(form.aliases),
        full_rate: amountInput(form.full_rate) || null,
        sliding_scale_rate: amountInput(form.sliding_scale_rate) || null,
        updated_at: utcNow(),
      });
      await session.update(
        client ? "client_updated" : "client_created",
        (draft) => {
          const others = draft.clients.filter((item) => item.id !== value.id);
          draft.clients = [...others, value];
        },
        () => value.display_name,
      );
      return `${value.display_name} saved.`;
    });
    if (saved && !client) form = initial();
  }

  const toggleArchived = () =>
    session.attempt(async () => {
      const archived = !client!.archived;
      await session.update(
        archived ? "client_archived" : "client_restored",
        (draft) => {
          Object.assign(draft.clients.find((item) => item.id === client!.id)!, { archived, updated_at: utcNow() });
        },
        () => client!.display_name,
      );
      return `${client!.display_name} ${archived ? "archived" : "restored"}.`;
    });
</script>

<form class="stack" onsubmit={save}>
  <div class="columns">
    <label>Name <input bind:value={form.display_name} required /></label>
    <label>Name on invoices <input bind:value={form.invoice_name} placeholder="Same as name" /></label>
    <label>Email <input type="email" bind:value={form.email} /></label>
    <label>Tax ID <input bind:value={form.tax_id} /></label>
  </div>
  <label>Billing address (needed for invoices) <textarea bind:value={form.billing_address}></textarea></label>
  <label>Calendar nicknames, one per line <textarea bind:value={form.aliases}></textarea></label>
  <div class="columns">
    <label>
      Session type
      <select bind:value={form.default_item_kind}>
        {#each Object.entries(ITEM_KIND_LABELS) as [value, label] (value)}<option {value}>{label}</option>{/each}
      </select>
    </label>
    <label>Own full rate <input inputmode="decimal" bind:value={form.full_rate} placeholder={billing.full_rate} /></label>
    <label>
      Own sliding scale rate
      <input inputmode="decimal" bind:value={form.sliding_scale_rate} placeholder={billing.sliding_scale_rate} />
    </label>
  </div>
  <label>Notes <textarea bind:value={form.notes}></textarea></label>
  <div class="row">
    <button class="primary" disabled={session.busy}>{client ? "Save changes" : "Add client"}</button>
    {#if client}
      <button type="button" onclick={toggleArchived} disabled={session.busy}>
        {client.archived ? "Restore" : "Archive"}
      </button>
    {/if}
  </div>
</form>
