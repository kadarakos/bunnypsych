/** Keeps the encrypted vault file in IndexedDB. Only ciphertext is ever stored. */

type Bytes = Uint8Array<ArrayBuffer>;

export interface StoredVault {
  file: Bytes;
  /** Changes on every save, so a tab can tell when another one has saved since. */
  revision: string;
}

export class VaultConflict extends Error {
  constructor() {
    super("The vault was changed in another tab. Reload this page and try again.");
  }
}

const STORE = "vault";
const CURRENT = "current";

function openDatabase(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open("bunnypsych", 1);
    request.onupgradeneeded = () => request.result.createObjectStore(STORE);
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

/** Run one transaction. Its result is read once the browser has committed it. */
async function transact<T>(
  mode: IDBTransactionMode,
  run: (store: IDBObjectStore, fail: (error: Error) => void) => () => T,
): Promise<T> {
  const database = await openDatabase();
  try {
    return await new Promise<T>((resolve, reject) => {
      const transaction = database.transaction(STORE, mode);
      const result = run(transaction.objectStore(STORE), (error) => {
        reject(error);
        transaction.abort();
      });
      transaction.oncomplete = () => resolve(result());
      transaction.onerror = transaction.onabort = () => reject(transaction.error);
    });
  } finally {
    database.close();
  }
}

export function loadStoredVault(): Promise<StoredVault | null> {
  return transact("readonly", (store) => {
    const request: IDBRequest<StoredVault | undefined> = store.get(CURRENT);
    return () => request.result ?? null;
  });
}

/**
 * Save the vault file and return its new revision.
 *
 * `expected` is the revision this tab last saw, or null when there should be no vault yet.
 */
export function saveVault(file: Bytes, expected: string | null): Promise<string> {
  const revision = crypto.randomUUID();
  return transact("readwrite", (store, fail) => {
    const request: IDBRequest<StoredVault | undefined> = store.get(CURRENT);
    request.onsuccess = () => {
      if ((request.result?.revision ?? null) !== expected) fail(new VaultConflict());
      else store.put({ file, revision } satisfies StoredVault, CURRENT);
    };
    return () => revision;
  });
}

export function deleteStoredVault(): Promise<void> {
  return transact("readwrite", (store) => {
    store.delete(CURRENT);
    return () => undefined;
  });
}
