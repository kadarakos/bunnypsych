<script lang="ts">
  import { untrack } from "svelte";
  import { dueDate } from "../core/invoicing";
  import { today } from "../core/dates";
  import { BillingSettings, ITEM_KIND_LABELS, MailSettings, PracticeSettings, type VaultData } from "../core/models";
  import { session } from "../session.svelte";
  import CalendarSettings from "./CalendarSettings.svelte";
  import { amountInput } from "./format";
  import VaultSettings from "./VaultSettings.svelte";

  let { data }: { data: VaultData } = $props();
  const TABS = ["Practice", "Billing", "Calendar", "Email", "Vault"] as const;
  let tab = $state<(typeof TABS)[number]>("Practice");

  let practice = $state(untrack(() => ({ ...data.settings.practice })));
  let billing = $state(untrack(() => ({ ...data.settings.billing })));
  let mail = $state(untrack(() => ({ ...data.settings.mail })));

  function save(event: SubmitEvent, change: (draft: VaultData["settings"]) => void) {
    event.preventDefault();
    return session.attempt(async () => {
      await session.update("settings_updated", (draft) => change(draft.settings));
      return "Settings saved.";
    });
  }

  const savePractice = (event: SubmitEvent) =>
    save(event, (settings) => {
      settings.practice = PracticeSettings.parse($state.snapshot(practice));
      practice = { ...settings.practice };
    });

  const saveBilling = (event: SubmitEvent) =>
    save(event, (settings) => {
      settings.billing = BillingSettings.parse({
        ...$state.snapshot(billing),
        full_rate: amountInput(billing.full_rate),
        sliding_scale_rate: amountInput(billing.sliding_scale_rate),
        vat_rate: amountInput(billing.vat_rate),
      });
      billing = { ...settings.billing };
    });

  const saveMail = (event: SubmitEvent) =>
    save(event, (settings) => {
      settings.mail = MailSettings.parse($state.snapshot(mail));
    });
</script>

<h1>Settings</h1>
<div class="row" role="group" aria-label="Settings sections">
  {#each TABS as name (name)}
    <button class={{ primary: tab === name }} aria-pressed={tab === name} onclick={() => (tab = name)}>{name}</button>
  {/each}
</div>

{#if tab === "Practice"}
  <form class="panel stack" onsubmit={savePractice}>
    <p class="muted">Shown as the sender on your invoices.</p>
    <div class="columns">
      <label>Practice name (needed for invoices) <input bind:value={practice.name} /></label>
      <label>Tax number or VAT ID (needed for invoices) <input bind:value={practice.tax_id} /></label>
      <label>Email <input type="email" bind:value={practice.email} /></label>
      <label>Phone <input bind:value={practice.phone} /></label>
      <label>IBAN <input bind:value={practice.iban} /></label>
      <label>BIC <input bind:value={practice.bic} /></label>
    </div>
    <label>Address (needed for invoices) <textarea bind:value={practice.address}></textarea></label>
    <label>Invoice footer <textarea bind:value={practice.invoice_footer}></textarea></label>
    <button class="primary" disabled={session.busy}>Save practice</button>
  </form>
{:else if tab === "Billing"}
  <form class="panel stack" onsubmit={saveBilling}>
    <div class="columns">
      <label>Currency <input bind:value={billing.currency} maxlength="3" required /></label>
      <label>Full rate <input inputmode="decimal" bind:value={billing.full_rate} required /></label>
      <label>Sliding scale rate <input inputmode="decimal" bind:value={billing.sliding_scale_rate} required /></label>
      <label>
        Session type for new clients
        <select bind:value={billing.default_item_kind}>
          {#each Object.entries(ITEM_KIND_LABELS) as [value, label] (value)}<option {value}>{label}</option>{/each}
        </select>
      </label>
      <label>VAT (%) <input inputmode="decimal" bind:value={billing.vat_rate} required /></label>
      <label>Service name on invoices <input bind:value={billing.service_label} required /></label>
      <label>Invoice number format <input bind:value={billing.invoice_number_format} required /></label>
      <label>Invoice number prefix <input bind:value={billing.invoice_prefix} /></label>
      <label>
        Days to pay after the month ends
        <input type="number" min="0" max="31" bind:value={billing.grace_days} required />
      </label>
    </div>
    <label>Tax note (needed when VAT is 0%) <input bind:value={billing.tax_note} /></label>
    <p class="muted">An invoice issued today would be due on {dueDate(today(), data.settings.billing)}.</p>
    <button class="primary" disabled={session.busy}>Save billing</button>
  </form>
{:else if tab === "Calendar"}
  <CalendarSettings {data} />
{:else if tab === "Email"}
  <form class="panel stack" onsubmit={saveMail}>
    <p class="muted">
      Available placeholders: {"{number} {client_name} {practice_name} {period_start} {period_end} {total} {currency} {due_date}"}
    </p>
    <label>Subject <input bind:value={mail.subject_template} required /></label>
    <label>Message <textarea rows="12" bind:value={mail.body_template} required></textarea></label>
    <button class="primary" disabled={session.busy}>Save email</button>
  </form>
{:else}
  <VaultSettings {data} />
{/if}
