from __future__ import annotations

import io
import urllib.error
import urllib.request
from datetime import date, datetime
from email.message import Message
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from bunnypsych.models import (
    AppSettings,
    CalendarLayer,
    CalendarSettings,
    GoogleAccount,
)
from bunnypsych.providers import NotConfigured, build_provider, provider_account
from bunnypsych.providers.base import ProviderAuthError, ProviderError
from bunnypsych.providers.google import (
    GoogleProvider,
    build_auth_url,
    exchange_code,
    refresh_account,
)
from bunnypsych.providers.mock import MockProvider

FIXTURE = Path(__file__).resolve().parents[1] / "data" / "mock_calendar.json"


def _mock_provider() -> MockProvider:
    return MockProvider(FIXTURE)


def test_mock_provider_lists_the_fixture_calendar() -> None:
    calendar = _mock_provider().list_calendars()[0]

    assert calendar.id == "mock-demo"
    assert calendar.label == "Mock practice calendar"
    assert calendar.provider == "mock"


def test_mock_provider_filters_by_local_date() -> None:
    events = _mock_provider().fetch_events(
        "mock-demo",
        date(2026, 9, 2),
        date(2026, 9, 2),
    )

    assert [event.title for event in events] == ["Confirmed: Béla"]


def test_mock_provider_event_ids_are_stable() -> None:
    provider = _mock_provider()
    first = provider.fetch_events("mock-demo", date(2026, 9, 1), date(2026, 9, 30))
    second = provider.fetch_events("mock-demo", date(2026, 9, 1), date(2026, 9, 30))

    assert [event.event_id for event in first] == [event.event_id for event in second]
    assert all(event.start.tzinfo is not None for event in first)


def test_mock_provider_rejects_unknown_calendar() -> None:
    with pytest.raises(ProviderError, match="mock-demo"):
        _mock_provider().fetch_events("something-else", date(2026, 9, 1), date(2026, 9, 2))


def test_build_mock_provider_needs_no_configuration() -> None:
    provider = build_provider("mock", AppSettings())

    assert provider.name == "mock"


def test_google_provider_requires_an_account() -> None:
    with pytest.raises(NotConfigured, match="Connect a Google account"):
        build_provider("google", AppSettings())


def test_google_provider_requires_client_credentials(monkeypatch) -> None:
    import bunnypsych.config as config
    monkeypatch.setattr(config, "google_client_id", lambda: "")
    monkeypatch.setattr(config, "google_client_secret", lambda: "")
    monkeypatch.setattr(config, "_CONFIG", {})
    import os
    monkeypatch.delenv("BUNNYPSYCH_GOOGLE_CLIENT_ID", raising=False)
    monkeypatch.delenv("BUNNYPSYCH_GOOGLE_CLIENT_SECRET", raising=False)
    settings = AppSettings(
        calendar=CalendarSettings(
            google_account=GoogleAccount(
                email="therapist@example.com",
                access_token="access",
                refresh_token="refresh",
                expires_at=9999999999,
            )
        )
    )

    with pytest.raises(NotConfigured, match="client ID"):
        build_provider("google", settings)


def test_google_provider_is_built_with_credentials() -> None:
    settings = AppSettings(
        calendar=CalendarSettings(
            google_client_id="client-id",
            google_client_secret="client-secret",
            google_account=GoogleAccount(
                email="therapist@example.com",
                access_token="access",
                refresh_token="refresh",
                expires_at=9999999999,
            ),
        )
    )

    provider = build_provider("google", settings)

    assert provider.name == "google"
    account = provider_account(provider)
    assert account is not None
    assert account.access_token == "access"


def _google_provider() -> GoogleProvider:
    return GoogleProvider(
        GoogleAccount(
            email="therapist@example.com",
            access_token="access",
            refresh_token="refresh",
            expires_at=9999999999,
        ),
        client_id="client-id",
        client_secret="client-secret",
        timezone="Europe/Budapest",
    )


def test_google_calendars_are_mapped_and_paginated(monkeypatch) -> None:
    seen: list[dict[str, str]] = []

    def fake_get(url: str, params: dict[str, str]) -> dict:
        seen.append(params)
        if "pageToken" in params:
            return {
                "items": [
                    {
                        "id": "second@example.com",
                        "summary": "Second calendar",
                        "timeZone": "Europe/Budapest",
                    }
                ]
            }
        return {
            "items": [
                {
                    "id": "primary",
                    "summary": "Therapist",
                    "summaryOverride": "Practice calendar",
                    "timeZone": "Europe/Budapest",
                    "primary": True,
                },
                {"summary": "No id is skipped"},
            ],
            "nextPageToken": "next-page",
        }

    provider = _google_provider()
    monkeypatch.setattr(provider, "_get", fake_get)

    calendars = provider.list_calendars()

    assert [item.id for item in calendars] == ["primary", "second@example.com"]
    assert calendars[0].label == "Practice calendar"
    assert calendars[0].primary is True
    assert seen[1]["pageToken"] == "next-page"


def test_google_events_are_filtered_to_the_local_date_window(monkeypatch) -> None:
    def fake_get(url: str, params: dict[str, str]) -> dict:
        return {
            "items": [
                {
                    "id": "inside",
                    "summary": "Session with Anna.",
                    "start": {"dateTime": "2026-10-25T09:00:00+01:00"},
                    "end": {"dateTime": "2026-10-25T10:00:00+01:00"},
                },
                {
                    "id": "outside",
                    "summary": "Session with Béla.",
                    "start": {"dateTime": "2026-10-30T09:00:00+01:00"},
                    "end": {"dateTime": "2026-10-30T10:00:00+01:00"},
                },
                {
                    "id": "no-summary",
                    "start": {"dateTime": "2026-10-25T11:00:00+01:00"},
                    "end": {"dateTime": "2026-10-25T12:00:00+01:00"},
                },
            ]
        }

    provider = _google_provider()
    monkeypatch.setattr(provider, "_get", fake_get)

    events = provider.fetch_events("primary", date(2026, 10, 25), date(2026, 10, 25))

    assert {item.event_id for item in events} == {
        "google:primary:inside",
        "google:primary:no-summary",
    }
    assert all(item.title != "None" for item in events)


def test_unknown_provider_is_rejected() -> None:
    with pytest.raises(NotConfigured, match="Unknown calendar provider"):
        build_provider("outlook", AppSettings())


def test_layer_defaults_to_the_mock_calendar_and_catch_all_pattern() -> None:
    layer = CalendarSettings().layers[0]

    assert layer.provider == "mock"
    assert layer.calendar_id == "mock-demo"
    assert layer.patterns == ["(nickname)"]
    assert layer.enabled


def test_layer_rejects_invalid_patterns() -> None:
    with pytest.raises(ValueError, match="must contain"):
        CalendarLayer(
            provider="mock",
            calendar_id="mock-demo",
            label="Bad pattern",
            patterns=["Session with Anna"],
        )


def test_event_datetime_parsing() -> None:
    # Keep this import local: the helper is intentionally private but the parsing
    # contract is important enough to pin down.
    provider = GoogleProvider.__new__(GoogleProvider)
    provider._tz = ZoneInfo("Europe/Budapest")

    event = provider._to_event(
        "primary",
        {
            "id": "abc",
            "summary": "Session with Anna.",
            "status": "confirmed",
            "etag": "etag-1",
            "recurringEventId": "series",
            "start": {"dateTime": "2026-10-25T09:00:00+01:00"},
            "end": {"dateTime": "2026-10-25T10:00:00+01:00"},
        },
    )

    assert event is not None
    assert event.event_id == "google:primary:abc"
    assert event.start == datetime.fromisoformat("2026-10-25T09:00:00+01:00")
    assert event.recurring_event_id == "series"
    assert event.all_day is False


def test_all_day_event_parsing() -> None:
    provider = GoogleProvider.__new__(GoogleProvider)
    provider._tz = ZoneInfo("Europe/Budapest")

    event = provider._to_event(
        "primary",
        {
            "id": "all-day",
            "summary": "Conference",
            "start": {"date": "2026-10-25"},
            "end": {"date": "2026-10-26"},
        },
    )

    assert event is not None
    assert event.all_day is True
    assert event.start.date() == date(2026, 10, 25)


def test_auth_url_contains_the_required_parameters() -> None:
    url = build_auth_url("client-id", "http://127.0.0.1:8501/", "state-123")

    assert "response_type=code" in url
    assert "access_type=offline" in url
    assert "prompt=consent" in url
    assert "state=state-123" in url
    assert "redirect_uri=http%3A%2F%2F127.0.0.1%3A8501%2F" in url


def test_exchange_code_builds_an_account(monkeypatch) -> None:
    captured: dict[str, str] = {}

    def fake_post(url: str, fields: dict[str, str]) -> dict:
        captured.update(fields)
        return {
            "access_token": "new-access",
            "refresh_token": "new-refresh",
            "expires_in": 3600,
            "scope": "openid email calendar.readonly",
        }

    monkeypatch.setattr("bunnypsych.providers.google._form_post", fake_post)
    monkeypatch.setattr("bunnypsych.providers.google._user_email", lambda token: "me@example.com")

    account = exchange_code("client-id", "client-secret", "http://localhost/", "code-1")

    assert captured["grant_type"] == "authorization_code"
    assert captured["code"] == "code-1"
    assert account.email == "me@example.com"
    assert account.access_token == "new-access"
    assert account.refresh_token == "new-refresh"
    assert account.expires_at > 0


def test_google_http_errors_use_the_error_body(monkeypatch) -> None:
    from bunnypsych.providers import google

    def fake_urlopen(request, timeout):
        raise urllib.error.HTTPError(
            request.full_url,
            400,
            "Bad Request",
            Message(),
            io.BytesIO(b'{"error": "invalid_grant"}'),
        )

    monkeypatch.setattr(google.urllib.request, "urlopen", fake_urlopen)
    request = urllib.request.Request("https://example.test/token")

    with pytest.raises(ProviderAuthError, match="invalid_grant"):
        google._read_json(request, auth=True)
    with pytest.raises(ProviderError, match="invalid_grant"):
        google._read_json(request, auth=False)


def test_refresh_account_keeps_the_refresh_token(monkeypatch) -> None:
    monkeypatch.setattr(
        "bunnypsych.providers.google._form_post",
        lambda url, fields: {"access_token": "fresh", "expires_in": 3600},
    )
    account = GoogleAccount(
        email="me@example.com",
        access_token="old",
        refresh_token="refresh",
        expires_at=1,
    )

    refreshed = refresh_account(account, "client-id", "client-secret")

    assert refreshed.access_token == "fresh"
    assert refreshed.refresh_token == "refresh"
    assert refreshed.expires_at > 1
