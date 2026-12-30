import { readFileSync } from "node:fs";
import "fake-indexeddb/auto";
import { beforeEach, describe, expect, test } from "vitest";
import { decryptVault, encryptVault, InvalidVault, newVaultKey, WrongPassphrase } from "../src/lib/core/crypto";
import { VaultData } from "../src/lib/core/models";
import { deleteStoredVault, loadStoredVault, saveVault, VaultConflict } from "../src/lib/platform/storage";

const PASSPHRASE = "correct horse battery staple";
const bytes = (...values: number[]) => new Uint8Array(values);

describe("encryption", () => {
  test("round trips without exposing plaintext", async () => {
    const file = await encryptVault("Secret Name", await newVaultKey(PASSPHRASE));
    expect(new TextDecoder("latin1").decode(file)).not.toContain("Secret Name");
    expect((await decryptVault(file, PASSPHRASE)).plaintext).toBe("Secret Name");
  });
  test("rejects wrong passphrases, tampering and other files", async () => {
    const file = await encryptVault("data", await newVaultKey(PASSPHRASE));
    await expect(decryptVault(file, "another passphrase")).rejects.toThrow(WrongPassphrase);
    file[file.length - 1]! ^= 0xff;
    await expect(decryptVault(file, PASSPHRASE)).rejects.toThrow(WrongPassphrase);
    await expect(decryptVault(bytes(1, 2, 3), PASSPHRASE)).rejects.toThrow(InvalidVault);
  });
  test("requires a long passphrase", async () => {
    await expect(newVaultKey("too short")).rejects.toThrow("at least 12");
  });
  test("opens a vault written by the Python app and drops its Google secrets", async () => {
    const file = new Uint8Array(readFileSync(new URL("fixtures/python-vault.bpv", import.meta.url)));
    const { plaintext } = await decryptVault(file, "python fixture passphrase");
    expect(plaintext).toContain("fake-client-secret");
    const data = VaultData.parse(JSON.parse(plaintext));
    expect(data.appointments).toHaveLength(19);
    expect(data.invoices).toMatchObject([
      { number: "2026-0001", subtotal: "72.50", vat_amount: "13.78", total: "86.28", status: "approved" },
    ]);
    expect(JSON.stringify(data)).not.toMatch(/fake-client-secret|fake-access-token/);
  });
});

describe("browser storage", () => {
  beforeEach(deleteStoredVault);

  test("saves and loads", async () => {
    expect(await loadStoredVault()).toBeNull();
    const revision = await saveVault(bytes(1), null);
    expect(await loadStoredVault()).toEqual({ file: bytes(1), revision });
  });
  test("refuses to overwrite a newer vault from another tab", async () => {
    const first = await saveVault(bytes(1), null);
    await saveVault(bytes(2), first);
    await expect(saveVault(bytes(3), first)).rejects.toThrow(VaultConflict);
    await expect(saveVault(bytes(3), null)).rejects.toThrow(VaultConflict);
    expect((await loadStoredVault())!.file).toEqual(bytes(2));
  });
});
