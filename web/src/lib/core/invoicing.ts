/** Draft generation, numbering and approval. Functions change the document they are given. */

import { addDays, endOfMonth, today, utcNow } from "./dates";
import { isZero } from "./decimal";
import {
  Invoice,
  localDay,
  type Appointment,
  type BillingSettings,
  type Client,
  type ItemKind,
  type PracticeSettings,
  type VaultData,
} from "./models";

const VAGUE_SERVICE_LABELS = new Set(["service", "services", "consulting", "beratung", "leistung"]);

export function rateFor(client: Client, kind: ItemKind, billing: BillingSettings): string {
  return kind === "full"
    ? (client.full_rate ?? billing.full_rate)
    : (client.sliding_scale_rate ?? billing.sliding_scale_rate);
}

export function dueDate(issued: string, billing: BillingSettings): string {
  return addDays(endOfMonth(issued), billing.grace_days);
}

function missingPracticeDetails(practice: PracticeSettings, billing: BillingSettings): string[] {
  const label = billing.service_label;
  return [
    !practice.name && "practice name",
    !practice.address && "practice address",
    !practice.tax_id && "tax number / VAT ID",
    !label && "service description",
    VAGUE_SERVICE_LABELS.has(label.toLowerCase()) && `a clearer service description than “${label}”`,
    isZero(billing.vat_rate) && !billing.tax_note && "tax note explaining the 0% VAT",
  ].filter((item) => item !== false);
}

/** What still has to be filled in before these clients can be invoiced. */
export function generationIssues(data: VaultData, clients: Client[]): string[] {
  const practice = missingPracticeDetails(data.settings.practice, data.settings.billing);
  return [
    ...(practice.length ? [`Settings: ${practice.join(", ")}`] : []),
    ...clients.filter((client) => !client.billing_address).map((client) => `${client.display_name}: billing address`),
  ];
}

export function unbilledAppointments(data: VaultData, start = "", end = "9999-12-31"): Appointment[] {
  const active = new Set(data.clients.filter((client) => !client.archived).map((client) => client.id));
  return data.appointments
    .filter(
      (item) =>
        !item.removed &&
        item.status === "matched" &&
        active.has(item.client_id!) &&
        item.invoice_id === null &&
        item.billable !== false &&
        localDay(item) >= start &&
        localDay(item) <= end,
    )
    .sort((a, b) => Date.parse(a.start) - Date.parse(b.start));
}

/** Create one draft per client for the period and claim its sessions. */
export function generateDrafts(data: VaultData, start: string, end: string, issued = today()): Invoice[] {
  if (end < start) throw new Error("The invoice period end must not be before the start.");
  const { billing, practice } = data.settings;
  const sessions = Map.groupBy(unbilledAppointments(data, start, end), (item) => item.client_id!);
  const clients = data.clients.filter((client) => sessions.has(client.id));

  const issues = generationIssues(data, clients);
  if (issues.length) throw new Error(`Required details are missing:\n${issues.join("\n")}`);

  const drafts = clients.map((client) => {
    const kind = client.default_item_kind;
    const items = sessions.get(client.id)!;
    const invoice = Invoice.parse({
      client_id: client.id,
      seller: { name: practice.name, address: practice.address, tax_id: practice.tax_id, email: practice.email },
      buyer: {
        name: client.invoice_name,
        address: client.billing_address,
        tax_id: client.tax_id,
        email: client.email,
      },
      period_start: start,
      period_end: end,
      issue_date: issued,
      due_date: dueDate(issued, billing),
      currency: billing.currency,
      vat_rate: billing.vat_rate,
      items: items.map((session) => ({
        kind,
        appointment_id: session.id,
        date: localDay(session),
        description: billing.service_label,
        unit_price: rateFor(client, kind, billing),
      })),
      notes: billing.tax_note,
    });
    for (const session of items) Object.assign(session, { invoice_id: invoice.id, updated_at: utcNow() });
    return invoice;
  });
  data.invoices.push(...drafts);
  return drafts;
}

export function nextInvoiceNumber(data: VaultData, year: string): { number: string; sequence: number } {
  const { invoice_number_format, invoice_prefix } = data.settings.billing;
  const sequence = (data.invoice_counters[year] ?? 0) + 1;
  const formatted = invoice_number_format
    .replaceAll("{year}", year)
    .replace(/\{seq(?::0(\d+)d)?\}/g, (_, width?: string) => String(sequence).padStart(Number(width ?? 0), "0"));
  return { number: invoice_prefix + formatted, sequence };
}

function findInvoice(data: VaultData, id: string): Invoice {
  const invoice = data.invoices.find((item) => item.id === id);
  if (!invoice) throw new Error("Invoice not found.");
  return invoice;
}

/** Assign the final number. This is the only place where numbers are used up. */
export function approveInvoice(data: VaultData, id: string): Invoice {
  const invoice = findInvoice(data, id);
  if (invoice.status !== "draft") throw new Error("Only draft invoices can be approved.");
  const missing = [
    !invoice.seller.address && "practice address",
    !invoice.seller.tax_id && "tax number / VAT ID",
    !invoice.buyer.address && "client billing address",
    isZero(invoice.vat_rate) && !invoice.notes && "tax note explaining the 0% VAT",
    !invoice.items.length && "at least one line item",
  ].filter((item) => item !== false);
  if (missing.length) {
    throw new Error(`This draft is incomplete: ${missing.join(", ")}. Discard it, fix the details and generate it again.`);
  }

  const year = invoice.issue_date.slice(0, 4);
  const { number, sequence } = nextInvoiceNumber(data, year);
  Object.assign(invoice, { number, status: "approved", approved_at: utcNow() });
  data.invoice_counters[year] = sequence;
  return invoice;
}

/** Delete a draft and make its sessions billable again. */
export function discardDraft(data: VaultData, id: string): void {
  if (findInvoice(data, id).status !== "draft") throw new Error("Only draft invoices can be discarded.");
  data.invoices = data.invoices.filter((item) => item.id !== id);
  for (const session of data.appointments.filter((item) => item.invoice_id === id)) {
    Object.assign(session, { invoice_id: null, updated_at: utcNow() });
  }
}

export function markSent(data: VaultData, id: string): Invoice {
  const invoice = findInvoice(data, id);
  if (invoice.status !== "approved" && invoice.status !== "mail_draft_created") {
    throw new Error("Only approved invoices can be marked as sent.");
  }
  return Object.assign(invoice, { status: "sent", sent_at: utcNow() } as const);
}
