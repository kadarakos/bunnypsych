<script lang="ts">
  import { compact } from "../core/decimal";
  import { approveInvoice, discardDraft, markSent } from "../core/invoicing";
  import { draftMail } from "../core/mail";
  import { ITEM_KIND_LABELS, type Invoice, type VaultData } from "../core/models";
  import { download } from "../platform/download";
  import { invoiceFileName, invoicePdf } from "../platform/pdf";
  import { session } from "../session.svelte";

  let { invoice, settings }: { invoice: Invoice; settings: VaultData["settings"] } = $props();
  const mail = $derived(draftMail(invoice, settings.mail));
  let emailing = $state(false);

  const savePdf = () =>
    session.attempt(async () => download(await invoicePdf(invoice, settings.practice), invoiceFileName(invoice)));

  const approve = () =>
    session.attempt(async () => {
      const { number } = await session.update(
        "invoice_approved",
        (draft) => approveInvoice(draft, invoice.id),
        (approved) => approved.number!,
      );
      return `Invoice ${number} approved.`;
    });

  const discard = () =>
    session.attempt(async () => {
      await session.update("invoice_discarded", (draft) => discardDraft(draft, invoice.id));
      return "Draft discarded. Its sessions can be billed again.";
    });

  const sent = () =>
    session.attempt(async () => {
      await session.update(
        "invoice_sent",
        (draft) => markSent(draft, invoice.id),
        () => invoice.number!,
      );
    });
</script>

<details>
  <summary>
    {invoice.number ?? "Draft"} · {invoice.buyer.name} · {invoice.total}
    {invoice.currency}{invoice.status === "sent" ? " · sent" : ""}
  </summary>
  <div class="stack">
    <p class="muted">
      {invoice.period_start} – {invoice.period_end} · issued {invoice.issue_date} · due {invoice.due_date}
    </p>
    <div class="scroll">
      <table>
        <thead>
          <tr><th>Date</th><th>Description</th><th>Type</th><th class="number">Amount</th></tr>
        </thead>
        <tbody>
          {#each invoice.items as item, index (index)}
            <tr>
              <td>{item.date}</td>
              <td>{item.description}</td>
              <td>{ITEM_KIND_LABELS[item.kind]}</td>
              <td class="number">{item.amount}</td>
            </tr>
          {/each}
        </tbody>
      </table>
    </div>
    <p>
      Subtotal {invoice.subtotal} · VAT {compact(invoice.vat_rate)}% {invoice.vat_amount} ·
      <strong>Total {invoice.total} {invoice.currency}</strong>
    </p>

    {#if invoice.status === "draft"}
      <p class="muted">Approving assigns the final number and locks the invoice.</p>
      <div class="row">
        <button class="primary" onclick={approve} disabled={session.busy}>Approve</button>
        <button onclick={savePdf} disabled={session.busy}>Preview PDF</button>
        <button onclick={discard} disabled={session.busy}>Discard draft</button>
      </div>
    {:else}
      <div class="row">
        <button onclick={savePdf} disabled={session.busy}>{session.busy ? "Working…" : "Download PDF"}</button>
        <button onclick={() => (emailing = !emailing)} aria-expanded={emailing}>Prepare email</button>
      </div>
      {#if emailing}
        <div class="panel stack">
          <p><span class="muted">To:</span> {mail.to || "no email address saved for this client"}</p>
          <p><span class="muted">Subject:</span> {mail.subject}</p>
          <pre>{mail.body}</pre>
          <p class="notice">
            1. Download the PDF. 2. Open the email. 3. Attach the PDF and send it.
          </p>
          <div class="row">
            <button onclick={savePdf} disabled={session.busy}>Download PDF</button>
            <a class="button primary" href={mail.url} target="_blank" rel="noopener">Open email</a>
            {#if invoice.status !== "sent"}
              <button onclick={sent} disabled={session.busy}>Mark as sent</button>
            {/if}
          </div>
        </div>
      {/if}
    {/if}
  </div>
</details>
