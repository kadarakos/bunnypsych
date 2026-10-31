"""Turn provider events into appointments using a layer's title patterns."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from bunnypsych.models import (
    Appointment,
    AppointmentStatus,
    CalendarLayer,
    CalendarSettings,
    LinkSource,
)
from bunnypsych.nickname import parse_nickname
from bunnypsych.patterns import match_any
from bunnypsych.providers.base import CalendarEvent


@dataclass
class LayerPreview:
    """Appointments a layer would ingest for a date range."""

    layer: CalendarLayer
    appointments: list[Appointment] = field(default_factory=list)
    fetched: int = 0
    skipped: int = 0

    @property
    def matched(self) -> int:
        return len(self.appointments)


def _ignored(nickname: str, ignore_pattern: str) -> bool:
    return bool(ignore_pattern and re.search(ignore_pattern, nickname, re.IGNORECASE))


def events_to_appointments(
    events: list[CalendarEvent],
    layer: CalendarLayer,
    settings: CalendarSettings,
) -> LayerPreview:
    """Apply the layer's patterns and ignore rules to raw events.

    Events that do not match any pattern are deliberately dropped: the pattern
    is what defines an invoiceable session. Events that match a pattern but hit
    the ignore-title rule are kept as ``ignored`` so the UI can show them.
    """
    preview = LayerPreview(layer=layer, fetched=len(events))

    for event in events:
        if settings.ignore_all_day and event.all_day:
            preview.skipped += 1
            continue
        if not event.title.strip():
            preview.skipped += 1
            continue

        patterns = [p.strip() for p in layer.patterns if p and p.strip()]
        if not patterns:
            nickname = parse_nickname(event.title, settings.nickname_noise)
            if not nickname:
                preview.skipped += 1
                continue
            ignored = _ignored(nickname, settings.ignore_titles)
            status = AppointmentStatus.IGNORED if ignored else AppointmentStatus.UNMATCHED
            if event.status == "cancelled":
                status = AppointmentStatus.IGNORED
            preview.appointments.append(
                Appointment(
                    calendar_id=layer.calendar_id,
                    event_id=event.event_id,
                    recurring_event_id=event.recurring_event_id,
                    nickname=nickname,
                    raw_title=event.title,
                    start=event.start,
                    end=event.end,
                    status=status,
                    link_source=(
                        LinkSource.IGNORED
                        if status == AppointmentStatus.IGNORED
                        else LinkSource.AUTO
                    ),
                    etag=event.etag,
                )
            )
            continue

        if event.status == "cancelled":
            preview.skipped += 1
            continue

        matched = match_any(patterns, event.title)
        if matched is None:
            preview.skipped += 1
            continue

        _, fields = matched
        nickname = parse_nickname(fields.get("nickname", ""), settings.nickname_noise)
        if not nickname:
            preview.skipped += 1
            continue

        ignored = _ignored(nickname, settings.ignore_titles)
        preview.appointments.append(
            Appointment(
                calendar_id=layer.calendar_id,
                event_id=event.event_id,
                recurring_event_id=event.recurring_event_id,
                nickname=nickname,
                raw_title=event.title,
                start=event.start,
                end=event.end,
                status=AppointmentStatus.IGNORED if ignored else AppointmentStatus.UNMATCHED,
                link_source=LinkSource.IGNORED if ignored else LinkSource.AUTO,
                etag=event.etag,
            )
        )

    preview.appointments.sort(key=lambda item: (item.start, item.id))
    return preview
