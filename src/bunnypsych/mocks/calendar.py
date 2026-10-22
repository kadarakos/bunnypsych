"""Mock calendar adapter.

The POC starts with a local JSON file instead of the Google Calendar API. The
shape intentionally mirrors what ingestion will eventually produce: an event has
a title and a time, and the nickname is parsed from the title.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Self
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, field_validator, model_validator

from bunnypsych.models import (
    Appointment,
    AppointmentStatus,
    LinkSource,
    StrictModel,
)
from bunnypsych.nickname import parse_nickname
from bunnypsych.rules import DEFAULT_IGNORE_TITLES

DEFAULT_MOCK_PATH = Path("data/mock_calendar.json")


class MockCalendarEvent(StrictModel):
    """A single raw calendar event: just a title and a time."""

    title: str = Field(min_length=1, max_length=300)
    start: datetime
    end: datetime | None = None

    @field_validator("title")
    @classmethod
    def _title_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("event title must not be blank")
        return value

    @model_validator(mode="after")
    def _check_times(self) -> Self:
        if self.end is None:
            return self
        if (self.start.tzinfo is None) != (self.end.tzinfo is None):
            raise ValueError("start and end must both be timezone-aware or both be naive")
        if self.end <= self.start:
            raise ValueError("event end must be after start")
        return self


class MockCalendar(StrictModel):
    calendar_id: str = "mock-demo"
    label: str = "Mock practice calendar"
    timezone: str = "Europe/Budapest"
    events: list[MockCalendarEvent] = Field(default_factory=list)

    @field_validator("timezone")
    @classmethod
    def _known_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"unknown timezone: {value}") from exc
        return value


def load_mock_calendar(path: str | Path = DEFAULT_MOCK_PATH) -> MockCalendar:
    """Load and validate the mock calendar JSON file."""
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return MockCalendar.model_validate(payload)


def mock_event_id(calendar_id: str, event: MockCalendarEvent) -> str:
    """Stable source id so repeated imports update instead of duplicating."""
    fingerprint = "\x1f".join((calendar_id, event.title, event.start.isoformat()))
    digest = hashlib.sha256(fingerprint.encode("utf-8")).hexdigest()[:12]
    return f"mock-{digest}"


def _as_aware(value: datetime, tz: ZoneInfo) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=tz)


def to_appointments(
    calendar: MockCalendar,
    *,
    noise_tokens: Sequence[str] | None = None,
    ignore_pattern: str = DEFAULT_IGNORE_TITLES,
) -> list[Appointment]:
    """Convert raw mock events into appointment records.

    Ignored titles are kept (with an ``ignored`` status) rather than dropped, so
    the POC can show what was skipped and why.
    """
    tz = ZoneInfo(calendar.timezone)
    appointments: list[Appointment] = []

    for event in calendar.events:
        start = _as_aware(event.start, tz)
        end = _as_aware(event.end, tz) if event.end is not None else None
        nickname = parse_nickname(event.title, noise_tokens)
        ignored = bool(ignore_pattern and re.search(ignore_pattern, nickname, re.IGNORECASE))

        appointments.append(
            Appointment(
                calendar_id=calendar.calendar_id,
                event_id=mock_event_id(calendar.calendar_id, event),
                nickname=nickname,
                raw_title=event.title,
                start=start,
                end=end,
                status=AppointmentStatus.IGNORED if ignored else AppointmentStatus.UNMATCHED,
                link_source=LinkSource.IGNORED if ignored else LinkSource.AUTO,
            )
        )

    return appointments
