<script lang="ts">
  import { untrack } from "svelte";
  import { previousMonth, today } from "../core/dates";
  import { add } from "../core/decimal";
  import { generateDrafts, generationIssues, rateFor, unbilledAppointments } from "../core/invoicing";
  import { ITEM_KIND_LABELS, localDay, type VaultData } from "../core/models";
  import { session } from "../session.svelte";
  import { plural } from "./format";
  import InvoiceCard from "./InvoiceCard.svelte";

  let { data }: { data: VaultData } = $props();

  let { start, end } = $state(
    untrack(() => {
      const days = unbilledAppointments(data).map(localDay).sort();
      return days.length ? { start: days[0]!, end: days.at(-1)! } : previousMonth(today());
    }),
  );

  const rows = $derived(
    unbilledAppointments(data, start, end).map((item) => {
      const client = data.clients.find((candidate) => candidate.id === item.client_id)!;
      const kind = client.default_item_kind;
      return { item, client, kind, rate: rateFor(client, kind, data.settings.billing) };
    }),
  );
  const issues = $derived(rows.length ? generationIssues(data, [...new Set(rows.map((row) => row.client))]) : []);
  const drafts = $derived(data.invoices.filter((item) => item.status === "draft"));
  const final = $derived(
    data.invoices
      .filter((item) => item.status !== "draft")
      .sort((a, b) => (b.approved_at ?? "").localeCompare(a.approved_at ?? "")),
  );

  const generate = () =>
    session.attempt(async () => {
      const created = await session.update(
        "invoices_generated",
        (draft) => generateDrafts(draft, start, end),
        (invoices) => plural(invoices.length, "draft"),
      );
      return `${plural(created.length, "draft invoice")} created.`;
    });
</script>

<h1>Invoices</h1>
<div class="columns">
  <label>Period start <input type="date" bind:value={start} /></label>
  <label>Period end <input type="date" bind:value={end} /></label>
</div>

{#if !rows.length}
  <p class="notice">No unbilled sessions in this period.</p>
{:else}
  <div class="scroll">
    <table>
      <thead><tr><th>Client</th><th>Date</th><th>Type</th><th class="number">Rate</th></tr></thead>
      <tbody>
        {#each rows as { item, client, kind, rate } (item.id)}
          <tr>
            <td>{client.display_name}</td>
            <td>{localDay(item)}</td>
            <td>{ITEM_KIND_LABELS[kind]}</td>
            <td class="number">{rate}</td>
          </tr>
        {/each}
      </tbody>
    </table>
  </div>
  <p class="muted">
    {plural(rows.length, "session")} · {add(...rows.map((row) => row.rate))}
    {data.settings.billing.currency} before VAT
  </p>
  {#if issues.length}
    <p class="notice bad">{`Fill in these details before invoicing:\n${issues.join("\n")}`}</p>
  {/if}
  <button class="primary" onclick={generate} disabled={session.busy || issues.length > 0}>
    Create draft invoices
  </button>
{/if}

<h2>Drafts</h2>
{#each drafts as invoice (invoice.id)}
  <InvoiceCard {invoice} settings={data.settings} />
{:else}
  <p class="muted">No drafts.</p>
{/each}

<h2>Approved</h2>
{#each final as invoice (invoice.id)}
  <InvoiceCard {invoice} settings={data.settings} />
{:else}
  <p class="muted">No approved invoices yet.</p>
{/each}
