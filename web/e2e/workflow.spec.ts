import { readFile } from "node:fs/promises";
import { expect, test } from "@playwright/test";
import { createVault, open, PASSPHRASE, press, watchErrors } from "./helpers";

test("from demo calendar to PDF, email, backup and restore", async ({ page, browser }, info) => {
  const errors = watchErrors(page);
  const requests: string[] = [];
  page.on("request", (request) => requests.push(request.url()));
  await createVault(page);

  await open(page, "Settings");
  await page.getByLabel("Practice name").fill("Praxis Example");
  await page.getByLabel("Tax number").fill("12/345/67890");
  await page.getByLabel("Address (needed").fill("Example Street 1\n10115 Berlin");
  await page.getByLabel("IBAN").fill("gb82 west 1234 5698 7654 32");
  await press(page, "Save practice");
  await expect(page.getByLabel("IBAN")).toHaveValue("GB82WEST12345698765432");
  await press(page, "Calendar");
  await press(page, "Use demo calendar");
  await press(page, "Add calendar");
  await expect(page.getByRole("status")).toContainText("saved");

  await open(page, "Sync");
  await page.getByLabel("From").fill("2026-09-01");
  await page.getByLabel("To", { exact: true }).fill("2026-09-30");
  await press(page, "Fetch sessions");
  await press(page, "Import 14 sessions");
  await expect(page.getByRole("status")).toContainText("14 sessions added");

  await open(page, "Inbox");
  await page.getByRole("region", { name: "Eszter", exact: true }).getByRole("button", { name: "Create as new" }).click();
  await expect(page.getByRole("status")).toContainText("Client Eszter created");
  const zoom = page.getByRole("region", { name: "Eszter | Zoom" });
  await zoom.getByRole("combobox").selectOption({ label: "Eszter" });
  await zoom.getByRole("button", { name: "Link to client" }).click();
  await expect(zoom).toHaveCount(0);

  await open(page, "Invoices");
  await expect(page.getByText("Eszter: billing address")).toBeVisible();
  await expect(page.getByRole("button", { name: "Create draft invoices" })).toBeDisabled();
  await open(page, "Clients");
  await page.getByText("no billing address").click();
  const form = page.locator("details[open]");
  await form.getByLabel("Billing address").fill("Fő utca 2 #[x] $y$\n1011 Budapest");
  await form.getByLabel("Email").fill("eszter@example.com");
  await form.getByLabel("Own full rate").fill("72,5");
  await form.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByRole("status")).toContainText("Eszter saved");

  await open(page, "Invoices");
  await press(page, "Create draft invoices");
  await page.getByText("Draft · Eszter · 145.00 EUR").click();
  await press(page, "Approve");
  await page.getByText(/^\d{4}-0001 · Eszter/).click();
  await press(page, "Prepare email");
  const mail = new URL((await page.getByRole("link", { name: "Open email" }).getAttribute("href"))!);
  expect(mail.pathname).toBe("eszter@example.com");
  expect(mail.searchParams.get("body")).toContain("145.00 EUR");

  const pdfDownload = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download PDF" }).first().click();
  const pdf = await pdfDownload;
  expect(pdf.suggestedFilename()).toMatch(/^invoice_\d{4}-0001\.pdf$/);
  await pdf.saveAs(info.outputPath("invoice.pdf"));
  expect((await readFile(info.outputPath("invoice.pdf"))).subarray(0, 5).toString()).toBe("%PDF-");
  await page.screenshot({ path: info.outputPath("invoices.png"), fullPage: true });
  await press(page, "Mark as sent");
  await expect(page.getByText(/Eszter · 145.00\s+EUR · sent/)).toBeVisible();

  await open(page, "Settings");
  await press(page, "Vault");
  const backupDownload = page.waitForEvent("download");
  await press(page, "Download backup");
  await (await backupDownload).saveAs(info.outputPath("backup.bpv"));
  expect((await readFile(info.outputPath("backup.bpv"))).includes("Eszter")).toBe(false);

  await page.reload();
  await page.getByLabel("Passphrase", { exact: true }).fill("not the passphrase");
  await press(page, "Unlock");
  await expect(page.getByRole("alert")).toContainText("Wrong passphrase");
  await page.getByLabel("Passphrase", { exact: true }).fill(PASSPHRASE);
  await press(page, "Unlock");
  await open(page, "Invoices");
  await expect(page.getByText(/-0001 · Eszter/)).toBeVisible();

  const other = await (await browser.newContext()).newPage();
  await other.goto(page.url());
  await other.getByRole("button", { name: "Open a vault file or backup" }).click();
  await other.getByLabel("Vault file").setInputFiles(info.outputPath("backup.bpv"));
  await other.getByLabel("Passphrase", { exact: true }).fill(PASSPHRASE);
  await press(other, "Open vault");
  await open(other, "Clients");
  await expect(other.getByText(/^Eszter · Full/)).toBeVisible();
  await other.context().close();

  expect(errors).toEqual([]);
  // Google's script loads only on the calendar screens. Nothing else may leave the site.
  const outside = requests.filter((url) => !/^(http:\/\/localhost:4179\/|blob:)/.test(url));
  expect(outside.filter((url) => url !== "https://accounts.google.com/gsi/client")).toEqual([]);
});
