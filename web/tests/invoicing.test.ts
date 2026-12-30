import { expect, test } from "vitest";
import {
  approveInvoice,
  discardDraft,
  generateDrafts,
  generationIssues,
  markSent,
  nextInvoiceNumber,
  unbilledAppointments,
} from "../src/lib/core/invoicing";
import { draftMail } from "../src/lib/core/mail";
import { appointment, client, vault } from "./helpers";

const anna = client({ display_name: "Kovács Anna", billing_address: "Weg 1", email: "anna@example.com", full_rate: "90" });
const bela = client({
  display_name: "Béla",
  billing_address: "Weg 2",
  sliding_scale_rate: "30",
  default_item_kind: "sliding_scale",
});
const session = (id: string, client_id: string, day: string, values: object = {}) =>
  appointment("x", { event_id: id, client_id, status: "matched", start: `${day}T09:00:00+02:00`, ...values });

const ready = () =>
  vault({
    settings: {
      practice: { name: "Practice", address: "Street 1", tax_id: "12/345/67890" },
      billing: { invoice_prefix: "BP-", tax_note: "§ 19 UStG" },
    },
    clients: [anna, bela],
    appointments: [
      session("a1", anna.id, "2026-09-02"),
      session("a2", anna.id, "2026-09-09"),
      session("b1", bela.id, "2026-09-03"),
      session("early", anna.id, "2026-08-31"),
      session("old", bela.id, "2026-09-04", { invoice_id: "inv_old" }),
      appointment("unknown"),
    ],
  });
const september = (data = ready()) => ({
  data,
  drafts: generateDrafts(data, "2026-09-01", "2026-09-30", "2026-10-01"),
});

test("creates one draft per client with the right rate, dates and sessions", () => {
  const { data, drafts } = september();
  expect(drafts).toHaveLength(2);
  expect(drafts[0]).toMatchObject({ number: null, status: "draft", due_date: "2026-11-07", total: "180.00" });
  expect(drafts[0]!.items.map((item) => [item.date, item.unit_price])).toEqual([
    ["2026-09-02", "90.00"],
    ["2026-09-09", "90.00"],
  ]);
  expect(drafts[1]).toMatchObject({ total: "30.00", items: [{ kind: "sliding_scale" }] });
  expect(data.appointments.map((item) => item.invoice_id)).toEqual([
    drafts[0]!.id,
    drafts[0]!.id,
    drafts[1]!.id,
    null,
    "inv_old",
    null,
  ]);
});

test("a second run creates nothing", () => {
  const { data } = september();
  expect(september(data).drafts).toEqual([]);
  expect(data.invoices).toHaveLength(2);
});

test("numbers are used up only by approval", () => {
  const { data, drafts } = september();
  expect(nextInvoiceNumber(data, "2026")).toEqual({ number: "BP-2026-0001", sequence: 1 });
  expect(approveInvoice(data, drafts[0]!.id)).toMatchObject({ number: "BP-2026-0001", status: "approved" });
  expect(approveInvoice(data, drafts[1]!.id).number).toBe("BP-2026-0002");
  expect(data.invoice_counters).toEqual({ "2026": 2 });
  expect(() => approveInvoice(data, drafts[0]!.id)).toThrow("Only draft invoices");
});

test("an incomplete draft cannot be approved", () => {
  const { data, drafts } = september();
  drafts[0]!.items = [];
  expect(() => approveInvoice(data, drafts[0]!.id)).toThrow("line item");
  expect(data.invoice_counters).toEqual({});
});

test("discarding a draft frees its sessions", () => {
  const { data, drafts } = september();
  discardDraft(data, drafts[0]!.id);
  expect(unbilledAppointments(data, "2026-09-01")).toHaveLength(2);
  approveInvoice(data, drafts[1]!.id);
  expect(() => discardDraft(data, drafts[1]!.id)).toThrow("Only draft invoices");
});

test("only approved invoices can be marked as sent", () => {
  const { data, drafts } = september();
  expect(() => markSent(data, drafts[0]!.id)).toThrow("Only approved");
  approveInvoice(data, drafts[0]!.id);
  expect(markSent(data, drafts[0]!.id).status).toBe("sent");
});

test("missing details block generation and are named", () => {
  const data = ready();
  data.settings.practice.tax_id = "";
  data.settings.billing.service_label = "Service";
  data.clients[0]!.billing_address = "";
  expect(generationIssues(data, data.clients)).toEqual([
    "Settings: tax number / VAT ID, a clearer service description than “Service”",
    "Kovács Anna: billing address",
  ]);
  expect(() => september(data)).toThrow("Required details are missing");
  expect(data.invoices).toEqual([]);
});

test("rejects a reversed period", () => {
  expect(() => generateDrafts(ready(), "2026-09-30", "2026-09-01")).toThrow("must not be before");
});

test("archived clients and non-billable sessions are not billed", () => {
  const data = ready();
  data.clients[1]!.archived = true;
  data.appointments[0]!.billable = false;
  expect(unbilledAppointments(data, "2026-09-01").map((item) => item.event_id)).toEqual(["a2"]);
});

test("emails are filled in and safely encoded", () => {
  const { data, drafts } = september();
  const invoice = approveInvoice(data, drafts[0]!.id);
  data.settings.mail.subject_template = "Invoice {number} & {unknown}\nBcc: x@example.com";
  const mail = draftMail(invoice, data.settings.mail);
  expect(mail.subject).toBe("Invoice BP-2026-0001 & {unknown} Bcc: x@example.com");
  expect(mail.body).toContain("Amount due: 180.00 EUR");
  const url = new URL(mail.url);
  expect(url.pathname).toBe("anna@example.com");
  expect([...url.searchParams.keys()]).toEqual(["subject", "body"]);
  expect(url.searchParams.get("body")).toBe(mail.body.replaceAll("\n", "\r\n"));
});
