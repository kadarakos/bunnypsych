/**
 * The vault document. Field names and formats match the Python app, so its vaults open here.
 * Money is a decimal string, days are YYYY-MM-DD, and timestamps are ISO strings with an offset.
 */

import { z } from "zod";
import { isDay, isTimezone, utcNow } from "./dates";
import { add, isDecimal, money, multiply, percentOf } from "./decimal";
import { compilePattern, normalizeName } from "./patterns";

export function newId(prefix: string): string {
  return `${prefix}_${crypto.randomUUID().replaceAll("-", "").slice(0, 12)}`;
}

const text = z.string().trim();
const id = (prefix: string) => text.default(() => newId(prefix));
const timestamp = text.refine(
  (value) => /(Z|[+-]\d{2}:\d{2})$/.test(value) && !Number.isNaN(Date.parse(value)),
  "must be a date and time with a timezone",
);
const now = timestamp.default(utcNow);
const day = text.refine(isDay, "must be a valid date");
const decimal = text.refine(isDecimal, "enter a valid amount");
const amount = decimal.transform(money);
const percent = decimal.refine((value) => Number(value) <= 100, "must be at most 100");
const wholeNumber = (min: number, max: number) => z.number().int().min(min).max(max);

export const ItemKind = z.enum(["full", "sliding_scale"]);
export type ItemKind = z.infer<typeof ItemKind>;
export const ITEM_KIND_LABELS: Record<ItemKind, string> = { full: "Full", sliding_scale: "Sliding scale" };

export const PracticeSettings = z.strictObject({
  name: text.default(""),
  address: text.default(""),
  tax_id: text.default(""),
  email: text.default(""),
  phone: text.default(""),
  iban: text
    .transform((value) => value.replace(/[\s-]+/g, "").toUpperCase())
    .refine((value) => !value || /^[A-Z]{2}\d{2}[A-Z0-9]{11,30}$/.test(value), "is not a valid IBAN")
    .default(""),
  bic: text
    .transform((value) => value.replace(/\s+/g, "").toUpperCase())
    .refine((value) => !value || /^[A-Z]{6}[A-Z0-9]{2}([A-Z0-9]{3})?$/.test(value), "must be 8 or 11 characters")
    .default(""),
  invoice_footer: text.default(""),
});
export type PracticeSettings = z.infer<typeof PracticeSettings>;

export const BillingSettings = z.strictObject({
  currency: text
    .transform((value) => value.toUpperCase())
    .refine((value) => /^[A-Z]{3}$/.test(value), "must be a three-letter code")
    .default("EUR"),
  billing_unit: z.enum(["session", "hour"]).default("session"),
  full_rate: amount.default("60.00"),
  sliding_scale_rate: amount.default("40.00"),
  default_item_kind: ItemKind.default("full"),
  vat_rate: percent.default("0"),
  tax_note: text.default("Tax exempt."),
  payment_terms_mode: z.literal("end_of_month_plus_grace").default("end_of_month_plus_grace"),
  grace_days: wholeNumber(0, 31).default(7),
  service_label: text.default("Psychotherapy session"),
  invoice_number_format: text
    .refine(
      (value) =>
        value.includes("{year}") &&
        /\{seq(:0\d+d)?\}/.test(value) &&
        !/[{}]/.test(value.replace(/\{year\}|\{seq(:0\d+d)?\}/g, "")),
      "must contain {year} and {seq}, for example {year}-{seq:04d}",
    )
    .default("{year}-{seq:04d}"),
  invoice_prefix: text.default(""),
});
export type BillingSettings = z.infer<typeof BillingSettings>;

export const CalendarLayer = z.strictObject({
  id: id("cal"),
  provider: z.enum(["mock", "google"]),
  calendar_id: text.min(1).max(500),
  label: text.min(1, "is required").max(200),
  timezone: text.refine((value) => !value || isTimezone(value), "is not a known timezone").default(""),
  patterns: z
    .array(text)
    .transform((patterns) => patterns.filter(Boolean))
    .superRefine((patterns, context) => {
      for (const pattern of patterns) {
        try {
          compilePattern(pattern);
        } catch (error) {
          context.addIssue({ code: "custom", message: `“${pattern}”: ${(error as Error).message}` });
        }
      }
    })
    .default([]),
  enabled: z.boolean().default(true),
});
export type CalendarLayer = z.infer<typeof CalendarLayer>;

function isRegex(value: string): boolean {
  try {
    new RegExp(value, "iu");
    return true;
  } catch {
    return false;
  }
}

/** Unknown fields, such as the Python app's Google tokens and client secret, are dropped. */
export const CalendarSettings = z.object({
  ignore_titles: text.refine(isRegex, "is not a valid pattern").default(""),
  ignore_all_day: z.boolean().default(false),
  lookback_days: wholeNumber(1, 730).default(90),
  lookahead_days: wholeNumber(0, 365).default(30),
  timezone: text.refine(isTimezone, "is not a known timezone").default("Europe/Budapest"),
  layers: z.array(CalendarLayer).default([]),
});
export type CalendarSettings = z.infer<typeof CalendarSettings>;

export const MailSettings = z.object({
  subject_template: text.default("Invoice {number} – {practice_name}"),
  body_template: text.default(
    "Dear {client_name},\n\n" +
      "Please find attached invoice {number} for the period {period_start} – {period_end}.\n\n" +
      "Amount due: {total} {currency}\nDue date: {due_date}\n\nKind regards,\n{practice_name}",
  ),
});
export type MailSettings = z.infer<typeof MailSettings>;

export const AppSettings = z.strictObject({
  practice: PracticeSettings.prefault({}),
  billing: BillingSettings.prefault({}),
  calendar: CalendarSettings.prefault({}),
  mail: MailSettings.prefault({}),
});

export const Client = z
  .strictObject({
    id: id("cli"),
    display_name: text.min(1, "is required").max(200),
    invoice_name: text.max(200).default(""),
    email: text
      .max(320)
      .refine((value) => !value || /^[^\s@]+@[^\s@]+$/.test(value), "is not a valid email address")
      .default(""),
    billing_address: text.default(""),
    tax_id: text.default(""),
    aliases: z.array(text).default([]),
    full_rate: amount.nullable().default(null),
    sliding_scale_rate: amount.nullable().default(null),
    default_item_kind: ItemKind.default("full"),
    notes: text.default(""),
    archived: z.boolean().default(false),
    created_at: now,
    updated_at: now,
  })
  .transform((client) => {
    const invoice_name = client.invoice_name || client.display_name;
    const seen = new Set(["", normalizeName(client.display_name), normalizeName(invoice_name)]);
    const aliases = client.aliases.filter((alias) => {
      const key = normalizeName(alias);
      return !seen.has(key) && seen.add(key);
    });
    return { ...client, invoice_name, aliases };
  });
export type Client = z.infer<typeof Client>;

export const Appointment = z
  .strictObject({
    id: id("apt"),
    calendar_id: text.default("mock"),
    event_id: text.min(1),
    recurring_event_id: text.nullable().default(null),
    nickname: text.min(1).max(200),
    raw_title: text.default(""),
    start: timestamp,
    end: timestamp.nullable().default(null),
    status: z.enum(["unmatched", "ambiguous", "matched", "ignored"]).default("unmatched"),
    client_id: text.nullable().default(null),
    link_source: z.enum(["auto", "manual", "ignored"]).default("auto"),
    billable: z.boolean().nullable().default(null),
    billing_note: text.default(""),
    invoice_id: text.nullable().default(null),
    etag: text.nullable().default(null),
    removed: z.boolean().default(false),
    created_at: now,
    updated_at: now,
  })
  .refine((item) => !item.end || Date.parse(item.end) > Date.parse(item.start), "must end after it starts")
  .refine((item) => (item.status === "matched") === (item.client_id !== null), "only matched sessions have a client");
export type Appointment = z.infer<typeof Appointment>;

/** Billing day in the event's own timezone offset. */
export function localDay(appointment: Appointment): string {
  return appointment.start.slice(0, 10);
}

const Person = z.strictObject({
  name: text.min(1),
  address: text.default(""),
  tax_id: text.default(""),
  email: text.default(""),
});

export const InvoiceItem = z
  .strictObject({
    kind: ItemKind.default("full"),
    appointment_id: text.nullable().default(null),
    date: day,
    description: text.min(1).max(500),
    quantity: decimal.default("1"),
    unit_price: amount,
    amount: amount.default("0.00"),
  })
  .transform((item) => ({ ...item, amount: multiply(item.quantity, item.unit_price) }));

export const Invoice = z
  .strictObject({
    id: id("inv"),
    number: text.nullable().default(null),
    client_id: text,
    seller: Person,
    buyer: Person,
    period_start: day,
    period_end: day,
    issue_date: day,
    due_date: day,
    currency: text.default("EUR"),
    vat_rate: percent.default("0"),
    items: z.array(InvoiceItem).default([]),
    subtotal: amount.default("0.00"),
    vat_amount: amount.default("0.00"),
    total: amount.default("0.00"),
    notes: text.default(""),
    status: z.enum(["draft", "approved", "mail_draft_created", "sent", "void"]).default("draft"),
    mail_draft: z.unknown().default(null),
    created_at: now,
    approved_at: timestamp.nullable().default(null),
    sent_at: timestamp.nullable().default(null),
  })
  .refine((invoice) => invoice.period_end >= invoice.period_start, "The period must not end before it starts")
  .refine((invoice) => invoice.due_date >= invoice.issue_date, "The due date must not be before the issue date")
  .transform((invoice) => {
    const subtotal = add(...invoice.items.map((item) => item.amount));
    const vat_amount = percentOf(subtotal, invoice.vat_rate);
    return { ...invoice, subtotal, vat_amount, total: add(subtotal, vat_amount) };
  });
export type Invoice = z.infer<typeof Invoice>;

const Activity = z.strictObject({
  id: id("act"),
  at: now,
  action: text.min(1).max(100),
  detail: text.default(""),
  ref_id: text.nullable().default(null),
});

export const VaultData = z.strictObject({
  schema_version: z.literal(1).default(1),
  created_at: now,
  updated_at: now,
  settings: AppSettings.prefault({}),
  clients: z.array(Client).default([]),
  appointments: z.array(Appointment).default([]),
  invoices: z.array(Invoice).default([]),
  invoice_counters: z.record(z.string(), z.number().int().nonnegative()).default({}),
  activity: z.array(Activity).default([]),
});
export type VaultData = z.infer<typeof VaultData>;

export function recordActivity(data: VaultData, action: string, detail = ""): void {
  data.activity = [...data.activity, Activity.parse({ action, detail })].slice(-500);
}

/** Turn a validation failure, or any other error, into text for the user. */
export function describeError(error: unknown): string {
  if (error instanceof z.ZodError) {
    return error.issues
      .map((issue) => {
        const field = issue.path.filter((part) => typeof part === "string").at(-1);
        return field ? `${String(field).replaceAll("_", " ")}: ${issue.message}` : issue.message;
      })
      .join("\n");
  }
  return error instanceof Error ? error.message : String(error);
}
