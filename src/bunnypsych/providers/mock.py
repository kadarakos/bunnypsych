"""Mock calendar provider backed by the local JSON fixture."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import ValidationError

from bunnypsych.config import mock_calendar_path
from bunnypsych.mocks.calendar import (
    MockCalendar,
    load_mock_calendar,
    mock_event_id,
)
from bunnypsych.providers.base import CalendarEvent, CalendarInfo, ProviderError


class MockProvider:
    """A read-only calendar plugin for the crate's demo fixture."""

    name = "mock"

    def __init__(self, path: str | Path | None = None) -> None:
        self._path = Path(path) if path is not None else mock_calendar_path()

    def _load(self) -> MockCalendar:
        try:
            return load_mock_calendar(self._path)
        except OSError as exc:
            raise ProviderError(f"Could not read the mock calendar: {exc}") from exc
        except (ValidationError, ValueError) as exc:
            raise ProviderError(f"The mock calendar file is invalid: {exc}") from exc

    def list_calendars(self) -> list[CalendarInfo]:
        calendar = self._load()
        return [
            CalendarInfo(
                id=calendar.calendar_id,
                label=calendar.label,
                provider=self.name,
                timezone=calendar.timezone,
                primary=True,
            )
        ]

    def fetch_events(self, calendar_id: str, start: date, end: date) -> list[CalendarEvent]:
        calendar = self._load()
        if calendar_id != calendar.calendar_id:
            raise ProviderError(
                f"The mock calendar is called {calendar.calendar_id!r}, not {calendar_id!r}."
            )
        tz = ZoneInfo(calendar.timezone)
        events: list[CalendarEvent] = []
        for event in calendar.events:
            start_dt = (
                event.start if event.start.tzinfo is not None else event.start.replace(tzinfo=tz)
            )
            end_dt = None
            if event.end is not None:
                end_dt = event.end if event.end.tzinfo is not None else event.end.replace(tzinfo=tz)
            if not start <= start_dt.date() <= end:
                continue
            events.append(
                CalendarEvent(
                    event_id=mock_event_id(calendar.calendar_id, event),
                    calendar_id=calendar.calendar_id,
                    title=event.title,
                    start=start_dt,
                    end=end_dt,
                )
            )
        return sorted(events, key=lambda item: item.start)
