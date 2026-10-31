from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest

from bunnypsych import google_oauth
from bunnypsych.models import GoogleAccount, utcnow
from bunnypsych.providers.base import ProviderAuthError
from bunnypsych.vault import Vault

PASSPHRASE = "correct horse battery staple"
REDIRECT = "http://127.0.0.1:8501/"


def _vault(tmp_path: Path) -> Vault:
    vault = Vault.create(tmp_path / "oauth.bpv", PASSPHRASE)
    vault.settings.calendar.google_client_id = "client-id"
    vault.settings.calendar.google_client_secret = "client-secret"
    vault.save()
    return vault


def test_begin_stores_state_and_returns_consent_url(tmp_path: Path) -> None:
    vault = _vault(tmp_path)

    url = google_oauth.begin(vault, REDIRECT)

    assert "accounts.google.com/o/oauth2/v2/auth" in url
    assert "state=" in url
    assert "calendar.readonly" in url
    assert vault.settings.calendar.oauth_state
    assert vault.settings.calendar.oauth_redirect_uri == REDIRECT


def test_complete_rejects_a_wrong_state(tmp_path: Path, monkeypatch) -> None:
    vault = _vault(tmp_path)
    google_oauth.begin(vault, REDIRECT)

    with pytest.raises(ProviderAuthError, match="could not be verified"):
        google_oauth.complete(vault, "code", "wrong-state")


def test_complete_stores_the_account(tmp_path: Path, monkeypatch) -> None:
    vault = _vault(tmp_path)
    google_oauth.begin(vault, REDIRECT)
    state = vault.settings.calendar.oauth_state
    account = GoogleAccount(
        email="therapist@example.com",
        access_token="access",
        refresh_token="refresh",
        expires_at=9999999999,
    )

    monkeypatch.setattr(google_oauth, "exchange_code", lambda *args: account)

    assert google_oauth.complete(vault, "code", state) == account
    assert vault.settings.calendar.google_account == account
    assert vault.settings.calendar.oauth_state == ""
    assert vault.settings.calendar.oauth_state_created_at is None
    assert vault.settings.calendar.oauth_redirect_uri == ""


def test_expired_state_is_rejected(tmp_path: Path, monkeypatch) -> None:
    vault = _vault(tmp_path)
    google_oauth.begin(vault, REDIRECT)
    state = vault.settings.calendar.oauth_state
    vault.settings.calendar.oauth_state_created_at = utcnow() - timedelta(minutes=16)

    with pytest.raises(ProviderAuthError, match="took too long"):
        google_oauth.complete(vault, "code", state)


def test_disconnect_clears_tokens(tmp_path: Path) -> None:
    vault = _vault(tmp_path)
    vault.settings.calendar.google_account = GoogleAccount(
        email="therapist@example.com",
        access_token="access",
        refresh_token="refresh",
        expires_at=9999999999,
    )

    google_oauth.disconnect(vault)

    assert vault.settings.calendar.google_account is None


def test_begin_requires_client_credentials(tmp_path: Path, monkeypatch) -> None:
    vault = Vault.create(tmp_path / "no-client.bpv", PASSPHRASE)
    import bunnypsych.config as config
    monkeypatch.setattr(config, "google_client_id", lambda: "")
    monkeypatch.setattr(config, "google_client_secret", lambda: "")
    monkeypatch.setattr(config, "_CONFIG", {})
    import os
    monkeypatch.delenv("BUNNYPSYCH_GOOGLE_CLIENT_ID", raising=False)
    monkeypatch.delenv("BUNNYPSYCH_GOOGLE_CLIENT_SECRET", raising=False)

    with pytest.raises(Exception, match="client ID"):
        google_oauth.begin(vault, REDIRECT)
