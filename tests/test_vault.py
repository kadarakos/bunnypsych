from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from bunnypsych.crypto import CorruptVault, WrongPassphrase
from bunnypsych.models import Client, InvoiceItemKind, PracticeSettings
from bunnypsych.vault import Vault, VaultError, VaultExists, VaultNotFound

PASSPHRASE = "correct horse battery staple"
NEW_PASSPHRASE = "a different long passphrase"


def make_vault(tmp_path: Path) -> Vault:
    return Vault.create(tmp_path / "vault.bpv", PASSPHRASE)


def test_create_unlock_roundtrip(tmp_path: Path) -> None:
    vault = make_vault(tmp_path)
    vault.settings.practice = PracticeSettings(
        name="Dr. Kovács",
        iban="GB82WEST12345698765432",
        bic="WESTGB2L",
    )
    vault.save()

    unlocked = Vault.unlock(tmp_path / "vault.bpv", PASSPHRASE)

    assert unlocked.settings.practice.name == "Dr. Kovács"
    assert unlocked.settings.practice.iban == "GB82WEST12345698765432"


def test_wrong_passphrase_is_rejected(tmp_path: Path) -> None:
    make_vault(tmp_path)

    with pytest.raises(WrongPassphrase):
        Vault.unlock(tmp_path / "vault.bpv", "not the right passphrase")


def test_tampered_blob_is_rejected(tmp_path: Path) -> None:
    make_vault(tmp_path)
    path = tmp_path / "vault.bpv"
    blob = bytearray(path.read_bytes())
    blob[-1] ^= 0xFF
    path.write_bytes(bytes(blob))

    with pytest.raises(WrongPassphrase):
        Vault.unlock(path, PASSPHRASE)


def test_corrupt_header_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "vault.bpv"
    path.write_bytes(b"not a vault")

    with pytest.raises(CorruptVault):
        Vault.unlock(path, PASSPHRASE)


def test_create_refuses_to_overwrite(tmp_path: Path) -> None:
    make_vault(tmp_path)

    with pytest.raises(VaultExists):
        Vault.create(tmp_path / "vault.bpv", PASSPHRASE)


def test_unlock_missing_file(tmp_path: Path) -> None:
    with pytest.raises(VaultNotFound):
        Vault.unlock(tmp_path / "missing.bpv", PASSPHRASE)


def test_vault_never_contains_plaintext(tmp_path: Path) -> None:
    vault = make_vault(tmp_path)
    vault.add_client(Client(display_name="Unmistakable Secret Name"))

    assert b"Unmistakable Secret Name" not in (tmp_path / "vault.bpv").read_bytes()


def test_save_creates_backup_copy(tmp_path: Path) -> None:
    vault = make_vault(tmp_path)
    vault.add_client(Client(display_name="Anna"))

    assert (tmp_path / "vault.bpv.bak").exists()


def test_change_passphrase_keeps_data(tmp_path: Path) -> None:
    vault = make_vault(tmp_path)
    vault.add_client(Client(display_name="Anna"))
    vault.change_passphrase(NEW_PASSPHRASE)
    path = tmp_path / "vault.bpv"

    with pytest.raises(WrongPassphrase):
        Vault.unlock(path, PASSPHRASE)

    unlocked = Vault.unlock(path, NEW_PASSPHRASE)
    assert unlocked.data.clients[0].display_name == "Anna"


def test_client_crud_persists(tmp_path: Path) -> None:
    vault = make_vault(tmp_path)
    anna = Client(
        display_name="Kovács Anna",
        aliases=["Anna"],
        sliding_scale_rate=Decimal("35"),
        default_item_kind=InvoiceItemKind.SLIDING_SCALE,
    )
    vault.add_client(anna)

    unlocked = Vault.unlock(tmp_path / "vault.bpv", PASSPHRASE)
    stored = unlocked.get_client(anna.id)
    assert stored is not None
    assert stored.sliding_scale_rate == Decimal("35.00")
    assert stored.default_item_kind is InvoiceItemKind.SLIDING_SCALE

    updated = Client(
        id=anna.id,
        display_name="Kovács Anna M.",
        aliases=["Anna", "Anni"],
        full_rate=Decimal("55"),
        created_at=anna.created_at,
        archived=anna.archived,
    )
    unlocked.update_client(updated)

    reloaded = Vault.unlock(tmp_path / "vault.bpv", PASSPHRASE)
    assert reloaded.data.clients[0].display_name == "Kovács Anna M."
    assert reloaded.data.clients[0].aliases == ["Anna", "Anni"]
    assert reloaded.data.clients[0].full_rate == Decimal("55.00")


def test_archive_and_restore_client(tmp_path: Path) -> None:
    vault = make_vault(tmp_path)
    anna = vault.add_client(Client(display_name="Anna"))

    vault.set_client_archived(anna.id)
    stored = vault.get_client(anna.id)
    assert stored is not None
    assert stored.archived is True

    vault.set_client_archived(anna.id, archived=False)
    restored = vault.get_client(anna.id)
    assert restored is not None
    assert restored.archived is False


def test_client_operations_record_activity(tmp_path: Path) -> None:
    vault = make_vault(tmp_path)
    anna = vault.add_client(Client(display_name="Anna"))
    vault.set_client_archived(anna.id)

    actions = [entry.action for entry in vault.data.activity]
    assert "client_created" in actions
    assert "client_archived" in actions


def test_duplicate_client_id_is_rejected(tmp_path: Path) -> None:
    vault = make_vault(tmp_path)
    anna = Client(display_name="Anna")
    vault.add_client(anna)

    with pytest.raises(VaultError):
        vault.add_client(anna)


def test_update_missing_client_is_rejected(tmp_path: Path) -> None:
    vault = make_vault(tmp_path)

    with pytest.raises(VaultNotFound):
        vault.update_client(Client(display_name="Ghost"))
