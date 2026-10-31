"""Calendar provider registry.

Adding a provider is deliberately small: implement the protocol in a module and
add one line to :data:`PROVIDERS`.
"""

from __future__ import annotations

from typing import Literal

from bunnypsych.config import google_client_id, google_client_secret
from bunnypsych.models import AppSettings, GoogleAccount
from bunnypsych.providers.base import (
    CalendarEvent,
    CalendarInfo,
    CalendarProvider,
    NotConfigured,
    ProviderAuthError,
    ProviderError,
)
from bunnypsych.providers.google import GoogleProvider
from bunnypsych.providers.mock import MockProvider

ProviderName = Literal["mock", "google"]

PROVIDERS: dict[ProviderName, type[MockProvider] | type[GoogleProvider]] = {
    "mock": MockProvider,
    "google": GoogleProvider,
}

PROVIDER_LABELS: dict[ProviderName, str] = {
    "mock": "Mock calendar (demo)",
    "google": "Google Calendar",
}


def build_provider(
    name: str,
    settings: AppSettings,
    *,
    timezone: str | None = None,
) -> CalendarProvider:
    """Instantiate a provider from vault settings, or explain what is missing."""
    if name == "mock":
        return MockProvider()
    if name == "google":
        calendar = settings.calendar
        client_id = calendar.google_client_id or google_client_id()
        client_secret = calendar.google_client_secret or google_client_secret()
        account = calendar.google_account
        if account is None:
            raise NotConfigured("Connect a Google account first.")
        if not client_id or not client_secret:
            raise NotConfigured("Add a Google OAuth client ID and secret first.")
        return GoogleProvider(
            account,
            client_id=client_id,
            client_secret=client_secret,
            timezone=timezone or calendar.timezone,
        )
    raise NotConfigured(f"Unknown calendar provider: {name}")


def provider_account(provider: CalendarProvider) -> GoogleAccount | None:
    """Return the OAuth account a provider refreshed, if it has one.

    A provider may refresh its access token while fetching.  The UI uses this
    helper to persist the new token without every provider having to expose an
    ``account`` attribute.
    """
    account = getattr(provider, "account", None)
    return account if isinstance(account, GoogleAccount) else None


__all__ = [
    "PROVIDERS",
    "PROVIDER_LABELS",
    "CalendarEvent",
    "CalendarInfo",
    "CalendarProvider",
    "GoogleProvider",
    "MockProvider",
    "NotConfigured",
    "ProviderAuthError",
    "ProviderError",
    "ProviderName",
    "build_provider",
    "provider_account",
]
