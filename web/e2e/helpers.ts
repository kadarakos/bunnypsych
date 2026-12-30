import { expect, type Page } from "@playwright/test";

export const PASSPHRASE = "correct horse battery staple";

const GOOGLE_SCRIPT = "https://accounts.google.com/gsi/client";

/** Collect script errors and policy violations. Google's script tries to add a style we do not need. */
export function watchErrors(page: Page): string[] {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error" && message.location().url !== GOOGLE_SCRIPT) errors.push(message.text());
  });
  return errors;
}

export async function createVault(page: Page): Promise<void> {
  await page.goto("/");
  await page.getByLabel("Passphrase", { exact: true }).fill(PASSPHRASE);
  await page.getByLabel("Confirm passphrase").fill(PASSPHRASE);
  await page.getByRole("button", { name: "Create vault" }).click();
  await expect(page.getByRole("heading", { name: "Sync calendar" })).toBeVisible();
}

export const open = (page: Page, name: string) =>
  page.getByRole("navigation").getByRole("button", { name: new RegExp(`^${name}`) }).click();
export const press = (page: Page, name: string) => page.getByRole("button", { name, exact: true }).click();
