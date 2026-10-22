"""Encrypted JSON vault with atomic writes and a recovery copy."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from pydantic import ValidationError

from bunnypsych.crypto import (
    CorruptVault,
    WrongPassphrase,
    new_key,
    open_blob,
    seal,
)
from bunnypsych.models import ActivityEntry, AppSettings, Client, VaultData, utcnow


class VaultError(Exception):
    """Base error for vault persistence problems."""


class VaultExists(VaultError):
    """A vault already exists at the requested path."""


class VaultNotFound(VaultError):
    """No vault exists at the requested path."""


def _atomic_write(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("wb") as handle:
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())
    if path.exists():
        shutil.copy2(path, path.with_name(path.name + ".bak"))
    os.replace(temporary, path)


class Vault:
    """A decrypted vault held in memory; call :meth:`save` after mutations."""

    def __init__(self, path: Path, key: bytes, salt: bytes, data: VaultData) -> None:
        self.path = path
        self._key = key
        self._salt = salt
        self.data = data

    @classmethod
    def create(
        cls,
        path: str | Path,
        passphrase: str,
        data: VaultData | None = None,
    ) -> Vault:
        target = Path(path)
        if target.exists():
            raise VaultExists(f"A vault already exists at {target}.")
        key, salt = new_key(passphrase)
        vault = cls(target, key, salt, data or VaultData())
        vault.save()
        return vault

    @classmethod
    def unlock(cls, path: str | Path, passphrase: str) -> Vault:
        target = Path(path)
        if not target.exists():
            raise VaultNotFound(f"No vault found at {target}.")
        blob = target.read_bytes()
        plaintext, key, salt = open_blob(blob, passphrase)
        try:
            data = VaultData.model_validate_json(plaintext)
        except ValidationError as exc:
            raise CorruptVault("The vault decrypted, but its contents are invalid.") from exc
        return cls(target, key, salt, data)

    @property
    def settings(self) -> AppSettings:
        return self.data.settings

    def save(self) -> None:
        self.data.updated_at = utcnow()
        payload = self.data.model_dump_json(indent=2).encode("utf-8")
        _atomic_write(self.path, seal(payload, self._key, self._salt))

    def change_passphrase(self, new_passphrase: str) -> None:
        key, salt = new_key(new_passphrase)
        self._key = key
        self._salt = salt
        self.record("passphrase_changed")
        self.save()

    def record(self, action: str, detail: str = "", ref_id: str | None = None) -> None:
        self.data.activity.append(ActivityEntry(action=action, detail=detail, ref_id=ref_id))
        self.data.activity = self.data.activity[-500:]

    def get_client(self, client_id: str) -> Client | None:
        return next((client for client in self.data.clients if client.id == client_id), None)

    def add_client(self, client: Client) -> Client:
        if self.get_client(client.id) is not None:
            raise VaultError(f"A client with id {client.id} already exists.")
        self.data.clients.append(client)
        self.record("client_created", client.display_name, client.id)
        self.save()
        return client

    def update_client(self, client: Client) -> Client:
        for index, existing in enumerate(self.data.clients):
            if existing.id == client.id:
                client.updated_at = utcnow()
                self.data.clients[index] = client
                self.record("client_updated", client.display_name, client.id)
                self.save()
                return client
        raise VaultNotFound(f"No client with id {client.id}.")

    def set_client_archived(self, client_id: str, archived: bool = True) -> Client:
        client = self.get_client(client_id)
        if client is None:
            raise VaultNotFound(f"No client with id {client_id}.")
        client.archived = archived
        client.updated_at = utcnow()
        action = "client_archived" if archived else "client_restored"
        self.record(action, client.display_name, client.id)
        self.save()
        return client

    def backup_bytes(self) -> bytes:
        return self.path.read_bytes()

    def counts(self) -> dict[str, int]:
        return {
            "clients": len(self.data.clients),
            "appointments": len(self.data.appointments),
            "invoices": len(self.data.invoices),
        }


__all__ = [
    "Vault",
    "VaultError",
    "VaultExists",
    "VaultNotFound",
    "WrongPassphrase",
]
