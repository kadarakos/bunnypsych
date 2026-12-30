from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from bunnypsych import config, identity
from bunnypsych.ui import auth
from bunnypsych.vault import Vault

ROOT = Path(__file__).resolve().parents[1]
APP = str(ROOT / "app.py")
PASSPHRASE = "correct horse battery staple"


def test_local_vault_path_uses_override(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BUNNYPSYCH_VAULT_DIR", raising=False)
    monkeypatch.setenv("BUNNYPSYCH_VAULT", str(tmp_path / "single.bpv"))
    assert config.vault_path() == tmp_path / "single.bpv"


def test_hosted_vault_paths_are_isolated_and_stable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("BUNNYPSYCH_VAULT_DIR", str(tmp_path / "vaults"))
    monkeypatch.setenv("BUNNYPSYCH_VAULT", str(tmp_path / "ignored.bpv"))
    alice = config.vault_path("alice@example.com")
    bob = config.vault_path("bob@example.com")
    assert alice != bob
    assert alice == config.vault_path("alice@example.com")
    assert alice.parent == tmp_path / "vaults"
    assert alice.suffix == ".bpv"
    assert "../" not in str(alice)
    assert config.vault_path() == tmp_path / "ignored.bpv"


def test_hosted_header_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BUNNYPSYCH_AUTH_MODE", raising=False)
    assert identity.is_hosted() is False
    monkeypatch.setenv("BUNNYPSYCH_AUTH_MODE", "hosted")
    assert identity.is_hosted() is True
    assert identity.user_from_headers({"X-BunnyPsych-User": "alice@example.com"}) == (
        "alice@example.com"
    )
    assert identity.user_from_headers({}) is None
    assert identity.user_from_headers({"X-BunnyPsych-User": "../etc/passwd"}) is None
    assert identity.user_from_headers({"X-BunnyPsych-User": " "}) is None


def test_unlock_throttle(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(auth, "_attempts", {})
    key = "alice@example.com"
    for _ in range(auth._MAX_ATTEMPTS):
        assert auth._throttled(key) is False
        auth._record_failure(key)
    assert auth._throttled(key) is True
    auth._clear_failures(key)
    assert auth._throttled(key) is False


def test_identity_change_clears_cached_vault_and_oauth_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("BUNNYPSYCH_AUTH_MODE", "hosted")
    monkeypatch.setenv("BUNNYPSYCH_VAULT_DIR", str(tmp_path / "vaults"))
    monkeypatch.setattr(identity, "current_user", lambda: "bob@example.com")
    alice_vault = Vault.create(config.vault_path("alice@example.com"), PASSPHRASE)

    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["vault"] = alice_vault
    at.session_state["vault_user"] = "alice@example.com"
    at.session_state["google_auth_url"] = "https://accounts.google.com/secret"
    at.run()

    assert not at.exception
    assert "vault" not in at.session_state
    assert "google_auth_url" not in at.session_state
    assert any(item.value == "Create your vault" for item in at.subheader)


def test_hosted_mode_without_identity_is_blocked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("BUNNYPSYCH_AUTH_MODE", "hosted")
    monkeypatch.setenv("BUNNYPSYCH_VAULT_DIR", str(tmp_path / "vaults"))
    monkeypatch.setattr(identity, "current_user", lambda: None)
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    assert any("Authentication required" in e.value for e in at.error)
