"""Glue between the vault and the Google OAuth flow."""

from __future__ import annotations

import secrets
from datetime import timedelta

from bunnypsych.config import google_client_id, google_client_secret
from bunnypsych.models import GoogleAccount, utcnow
from bunnypsych.providers.base import NotConfigured, ProviderAuthError
from bunnypsych.providers.google import build_auth_url, exchange_code
from bunnypsych.vault import Vault

STATE_TTL = timedelta(minutes=15)


def credentials(vault: Vault) -> tuple[str, str]:
    """Return the configured OAuth client id and secret."""
    calendar = vault.settings.calendar
    return (
        calendar.google_client_id or google_client_id(),
        calendar.google_client_secret or google_client_secret(),
    )


def begin(vault: Vault, redirect_uri: str) -> str:
    """Store OAuth state in the vault and return the Google consent URL."""
    client_id, client_secret = credentials(vault)
    if not client_id or not client_secret:
        raise NotConfigured("Add a Google OAuth client ID and client secret first.")
    if not redirect_uri:
        raise NotConfigured("Set the OAuth redirect URI first.")

    state = secrets.token_urlsafe(24)
    calendar = vault.settings.calendar
    calendar.oauth_state = state
    calendar.oauth_state_created_at = utcnow()
    calendar.oauth_redirect_uri = redirect_uri
    vault.record("google_oauth_started", redirect_uri)
    vault.save()
    return build_auth_url(client_id, redirect_uri, state)


def complete(vault: Vault, code: str, state: str) -> GoogleAccount:
    """Verify the callback state and exchange the code for tokens."""
    calendar = vault.settings.calendar
    stored_state = calendar.oauth_state
    if not stored_state or not secrets.compare_digest(stored_state, state):
        raise ProviderAuthError("The Google login could not be verified. Please try again.")
    created = calendar.oauth_state_created_at
    if created is not None and utcnow() - created > STATE_TTL:
        raise ProviderAuthError("The Google login took too long. Please try again.")

    client_id, client_secret = credentials(vault)
    redirect_uri = calendar.oauth_redirect_uri or calendar.google_redirect_uri
    if not client_id or not client_secret or not redirect_uri:
        raise NotConfigured("The Google OAuth client is no longer configured.")

    account = exchange_code(client_id, client_secret, redirect_uri, code)
    calendar.google_account = account
    calendar.oauth_state = ""
    calendar.oauth_state_created_at = None
    calendar.oauth_redirect_uri = ""
    vault.record("google_oauth_connected", account.email, None)
    vault.save()
    return account


def disconnect(vault: Vault) -> None:
    """Forget the stored Google tokens."""
    calendar = vault.settings.calendar
    calendar.google_account = None
    calendar.oauth_state = ""
    calendar.oauth_state_created_at = None
    calendar.oauth_redirect_uri = ""
    vault.record("google_oauth_disconnected")
    vault.save()
