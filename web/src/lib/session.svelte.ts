/** The unlocked vault, the Google login and messages to the user, shared by every screen. */

import type { CalendarProvider } from "./core/calendar";
import { decryptVault, encryptVault, newVaultKey, type VaultKey } from "./core/crypto";
import { today, utcNow } from "./core/dates";
import { describeError, recordActivity, VaultData, type CalendarLayer } from "./core/models";
import { download } from "./platform/download";
import { googleCalendar, isFresh, signInToGoogle, signOutOfGoogle, type GoogleToken } from "./platform/google";
import { mockCalendar } from "./platform/mockCalendar";
import { loadStoredVault, saveVault, type StoredVault } from "./platform/storage";

export const GOOGLE_CLIENT_ID: string = import.meta.env.VITE_GOOGLE_CLIENT_ID ?? "";
const LAST_BACKUP = "bunnypsych-last-backup";

class Session {
  data = $state.raw<VaultData | null>(null);
  message = $state<{ text: string; error: boolean } | null>(null);
  busy = $state(false);
  googleToken = $state.raw<GoogleToken | null>(null);
  lastBackup = $state(localStorage.getItem(LAST_BACKUP));

  #key: VaultKey | null = null;
  #revision: string | null = null;

  /** Run a user action, showing a failure instead of throwing. Returns whether it succeeded. */
  async attempt(action: () => Promise<string | void> | string | void): Promise<boolean> {
    if (this.busy) return false;
    this.busy = true;
    this.message = null;
    try {
      const text = await action();
      if (text) this.message = { text, error: false };
      return true;
    } catch (error) {
      this.message = { text: describeError(error), error: true };
      return false;
    } finally {
      this.busy = false;
    }
  }

  async create(passphrase: string): Promise<void> {
    await this.#replace(VaultData.parse({}), await newVaultKey(passphrase), null);
  }

  async unlock({ file, revision }: StoredVault, passphrase: string): Promise<void> {
    const { plaintext, key } = await decryptVault(file, passphrase);
    this.data = VaultData.parse(JSON.parse(plaintext));
    this.#key = key;
    this.#revision = revision;
  }

  /** Open a vault file and keep it in this browser, replacing the vault stored here. */
  async restore(file: Uint8Array<ArrayBuffer>, passphrase: string): Promise<void> {
    const { plaintext, key } = await decryptVault(file, passphrase);
    const stored = await loadStoredVault();
    await this.#replace(VaultData.parse(JSON.parse(plaintext)), key, stored?.revision ?? null);
  }

  /**
   * Change the vault and save it. The change is made on a copy that takes effect only once it is
   * valid and stored, so a failure leaves everything as it was.
   */
  async update<T>(action: string, change: (data: VaultData) => T, detail?: (result: T) => string): Promise<T> {
    if (!this.data || !this.#key) throw new Error("The vault is locked.");
    const draft = structuredClone(this.data);
    const result = change(draft);
    recordActivity(draft, action, detail?.(result));
    await this.#replace(VaultData.parse({ ...draft, updated_at: utcNow() }), this.#key, this.#revision);
    return result;
  }

  async changePassphrase(passphrase: string): Promise<void> {
    const key = await newVaultKey(passphrase);
    const draft = structuredClone(this.data!);
    recordActivity(draft, "passphrase_changed");
    await this.#replace(draft, key, this.#revision);
  }

  async #replace(data: VaultData, key: VaultKey, expected: string | null): Promise<void> {
    this.#revision = await saveVault(await encryptVault(JSON.stringify(data), key), expected);
    this.#key = key;
    this.data = data;
  }

  async backup(): Promise<void> {
    const file = await encryptVault(JSON.stringify(this.data), this.#key!);
    download(new Blob([file], { type: "application/octet-stream" }), `bunnypsych-vault-${today()}.bpv`);
    this.lastBackup = today();
    localStorage.setItem(LAST_BACKUP, this.lastBackup);
  }

  lock(): void {
    this.data = null;
    this.#key = null;
    this.#revision = null;
    this.googleToken = null;
    this.message = null;
  }

  async connectGoogle(): Promise<string> {
    if (!GOOGLE_CLIENT_ID) throw new Error("Google login is not set up for this site yet.");
    if (!isFresh(this.googleToken)) this.googleToken = await signInToGoogle(GOOGLE_CLIENT_ID);
    return this.googleToken.value;
  }

  disconnectGoogle(): void {
    if (this.googleToken) signOutOfGoogle(this.googleToken);
    this.googleToken = null;
  }

  calendar(provider: CalendarLayer["provider"]): CalendarProvider {
    return provider === "mock" ? mockCalendar : googleCalendar(() => this.connectGoogle());
  }
}

export const session = new Session();
