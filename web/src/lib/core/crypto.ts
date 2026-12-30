/** Encrypted vault files: scrypt key derivation and AES-256-GCM, in the Python app's BPV1 format. */

import { scryptAsync } from "@noble/hashes/scrypt.js";

// Layout: magic (4) | salt (16) | nonce (12) | ciphertext and tag. The magic is authenticated too.
const MAGIC = new TextEncoder().encode("BPV1");
const SALT_END = MAGIC.length + 16;
const NONCE_END = SALT_END + 12;
const TAG_LENGTH = 16;
export const MIN_PASSPHRASE_LENGTH = 12;

export class WrongPassphrase extends Error {
  constructor() {
    super("Wrong passphrase, or the vault file is damaged.");
  }
}
export class InvalidVault extends Error {}

type Bytes = Uint8Array<ArrayBuffer>;

/** A derived key that cannot be exported, with the salt it belongs to. */
export interface VaultKey {
  key: CryptoKey;
  salt: Bytes;
}

async function deriveKey(passphrase: string, salt: Bytes): Promise<VaultKey> {
  const raw = await scryptAsync(new TextEncoder().encode(passphrase), salt, { N: 2 ** 15, r: 8, p: 1, dkLen: 32 });
  const key = await crypto.subtle.importKey("raw", new Uint8Array(raw), "AES-GCM", false, ["encrypt", "decrypt"]);
  return { key, salt };
}

export async function newVaultKey(passphrase: string): Promise<VaultKey> {
  if (passphrase.length < MIN_PASSPHRASE_LENGTH) {
    throw new Error(`Use a passphrase of at least ${MIN_PASSPHRASE_LENGTH} characters.`);
  }
  return deriveKey(passphrase, crypto.getRandomValues(new Uint8Array(16)));
}

export async function encryptVault(plaintext: string, { key, salt }: VaultKey): Promise<Bytes> {
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const encoded = new TextEncoder().encode(plaintext);
  const ciphertext = await crypto.subtle.encrypt({ name: "AES-GCM", iv, additionalData: MAGIC }, key, encoded);
  return new Uint8Array([...MAGIC, ...salt, ...iv, ...new Uint8Array(ciphertext)]);
}

export function assertVaultFile(file: Bytes): void {
  if (file.length < NONCE_END + TAG_LENGTH || MAGIC.some((byte, index) => file[index] !== byte)) {
    throw new InvalidVault("This file is not a BunnyPsych vault.");
  }
}

export async function decryptVault(file: Bytes, passphrase: string): Promise<{ plaintext: string; key: VaultKey }> {
  assertVaultFile(file);
  const key = await deriveKey(passphrase, file.slice(MAGIC.length, SALT_END));
  const algorithm = { name: "AES-GCM", iv: file.slice(SALT_END, NONCE_END), additionalData: MAGIC };
  try {
    const plaintext = await crypto.subtle.decrypt(algorithm, key.key, file.slice(NONCE_END));
    return { plaintext: new TextDecoder().decode(plaintext), key };
  } catch {
    throw new WrongPassphrase();
  }
}
