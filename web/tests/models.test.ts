import { expect, test } from "vitest";
import { rateFor } from "../src/lib/core/invoicing";
import {
  BillingSettings,
  CalendarLayer,
  describeError,
  Invoice,
  PracticeSettings,
  VaultData,
} from "../src/lib/core/models";
import { appointment, client, vault } from "./helpers";

const invoice = (values: object = {}) =>
  Invoice.parse({
    client_id: "cli_1",
    seller: { name: "Practice" },
    buyer: { name: "Kovács Anna" },
    period_start: "2026-09-01",
    period_end: "2026-09-30",
    issue_date: "2026-10-01",
    due_date: "2026-10-09",
    vat_rate: "27",
    items: ["2026-09-02", "2026-09-09"].map((date) => ({ date, description: "Session", unit_price: "60" })),
    ...values,
  });

test("clients get an invoice name and clean aliases", () => {
  const anna = client({ display_name: "Kovács Anna", aliases: [" Anna ", "anna", "Kovács Anna", "", "Anni"] });
  expect(anna.invoice_name).toBe("Kovács Anna");
  expect(anna.aliases).toEqual(["Anna", "Anni"]);
});

test("client rates fall back to the practice rates", () => {
  const billing = BillingSettings.parse({ full_rate: "100", sliding_scale_rate: "50" });
  const plain = client({ display_name: "Anna" });
  const custom = client({ display_name: "Béla", full_rate: "90", sliding_scale_rate: "0" });
  expect([rateFor(plain, "full", billing), rateFor(plain, "sliding_scale", billing)]).toEqual(["100.00", "50.00"]);
  expect([rateFor(custom, "full", billing), rateFor(custom, "sliding_scale", billing)]).toEqual(["90.00", "0.00"]);
});

test("bank details are normalized, without checking check digits", () => {
  const practice = PracticeSettings.parse({ iban: "gb82 west 1234 5698 7654 32", bic: "west gb 2l" });
  expect([practice.iban, practice.bic]).toEqual(["GB82WEST12345698765432", "WESTGB2L"]);
  expect(PracticeSettings.parse({ iban: "hu00 1177 3016 1111 1018 0000 0000" }).iban).toBe(
    "HU00117730161111101800000000",
  );
});

test("invoice totals are always recomputed", () => {
  const { subtotal, vat_amount, total } = invoice({ total: "1.00" });
  expect([subtotal, vat_amount, total]).toEqual(["120.00", "32.40", "152.40"]);
});

test.each<[string, () => unknown]>([
  ["a bad email", () => client({ display_name: "Anna", email: "not-an-email" })],
  ["a blank name", () => client({ display_name: "  " })],
  ["a bad IBAN", () => PracticeSettings.parse({ iban: "GBXXWEST12345698765432" })],
  ["a bad BIC", () => PracticeSettings.parse({ bic: "12345678" })],
  ["a negative rate", () => BillingSettings.parse({ full_rate: "-1" })],
  ["VAT over 100%", () => BillingSettings.parse({ vat_rate: "101" })],
  ["a number format without seq", () => BillingSettings.parse({ invoice_number_format: "{year}" })],
  ["an unknown number placeholder", () => BillingSettings.parse({ invoice_number_format: "{year}-{seq}-{x}" })],
  ["a bad pattern", () => CalendarLayer.parse({ provider: "mock", calendar_id: "a", label: "a", patterns: ["x"] })],
  ["a start without timezone", () => appointment("Anna", { start: "2026-09-01T09:00:00" })],
  ["an end before the start", () => appointment("Anna", { end: "2026-09-01T08:00:00Z" })],
  ["a matched session without client", () => appointment("Anna", { status: "matched" })],
  ["an ignored session with client", () => appointment("Anna", { status: "ignored", client_id: "cli_1" })],
  ["a due date before the issue date", () => invoice({ due_date: "2026-09-30" })],
  ["an unknown field", () => vault({ surprise: 1 })],
])("rejects %s", (_, build) => {
  expect(build).toThrow();
});

test("validation errors read as plain text", () => {
  const result = PracticeSettings.safeParse({ bic: "12345678" });
  expect(describeError(result.error)).toBe("bic: must be 8 or 11 characters");
});

test("a vault document survives a JSON round trip", () => {
  const data = vault({ clients: [client({ display_name: "Anna", full_rate: "35" })], invoices: [invoice()] });
  expect(VaultData.parse(JSON.parse(JSON.stringify(data)))).toEqual(data);
});
