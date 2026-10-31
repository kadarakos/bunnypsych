"""Provider-neutral calendar types.

A provider is a small plugin that can list the calendars an account exposes and
fetch events from one of them.  The rest of the app never talks to Google (or
the mock fixture) directly.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Protocol


class ProviderError(Exception):
    """Base class for provider problems that should be shown to the user."""


class NotConfigured(ProviderError):
    """The provider needs more setup (for example a Google login)."""


class ProviderAuthError(ProviderError):
    """The provider rejected or could not refresh credentials."""


@dataclass(frozen=True)
class CalendarInfo:
    """A calendar an account can read."""

    id: str
    label: str
    provider: str
    timezone: str = ""
    primary: bool = False


@dataclass(frozen=True)
class CalendarEvent:
    """One raw event from a provider, before pattern matching."""

    event_id: str
    calendar_id: str
    title: str
    start: datetime
    end: datetime | None = None
    all_day: bool = False
    status: str = "confirmed"
    etag: str | None = None
    recurring_event_id: str | None = None

    @property
    def local_date(self) -> date:
        return self.start.date()


class CalendarProvider(Protocol):
    """The interface every calendar plugin implements."""

    name: str

    def list_calendars(self) -> list[CalendarInfo]:
        """Return calendars the configured account can read."""
        ...

    def fetch_events(
        self,
        calendar_id: str,
        start: date,
        end: date,
    ) -> list[CalendarEvent]:
        """Return events whose local date falls in ``[start, end]``."""
        ...
