from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from bunnypsych.calendar_sync import events_to_appointments
from bunnypsych.models import CalendarLayer, CalendarSettings
from bunnypsych.providers.base import CalendarEvent

FIXTURE = Path(__file__).resolve().parents[1] / "data" / "mock_calendar.json"


def _layer(patterns: list[str] | None = None) -> CalendarLayer:
    return CalendarLayer(
        provider="mock",
        calendar_id="mock-demo",
        label="Demo",
        patterns=patterns or ["Session with (nickname)."],
    )


def _event(
    title: str,
    *,
    start: datetime | None = None,
    all_day: bool = False,
    status: str = "confirmed",
) -> CalendarEvent:
    return CalendarEvent(
        event_id=f"event-{title}",
        calendar_id="mock-demo",
        title=title,
        start=start or datetime(2026, 10, 25, 9, 0, tzinfo=ZoneInfo("Europe/Budapest")),
        all_day=all_day,
        status=status,
    )


def test_matching_events_become_appointments() -> None:
    preview = events_to_appointments(
        [_event("Session with Anna."), _event("Session with Béla.")],
        _layer(),
        CalendarSettings(),
    )

    assert preview.fetched == 2
    assert preview.matched == 2
    assert preview.skipped == 0
    assert {item.nickname for item in preview.appointments} == {"Anna", "Béla"}
    assert all(item.raw_title.startswith("Session with") for item in preview.appointments)


def test_non_matching_events_are_dropped() -> None:
    preview = events_to_appointments(
        [_event("Session with Anna."), _event("Team meeting")],
        _layer(),
        CalendarSettings(),
    )

    assert preview.matched == 1
    assert preview.skipped == 1
    assert [item.nickname for item in preview.appointments] == ["Anna"]


def test_all_day_events_are_skipped_by_default() -> None:
    preview = events_to_appointments(
        [_event("Session with Anna.", all_day=True)],
        _layer(),
        CalendarSettings(ignore_all_day=True),
    )

    assert preview.matched == 0
    assert preview.skipped == 1


def test_cancelled_events_are_skipped() -> None:
    preview = events_to_appointments(
        [_event("Session with Anna.", status="cancelled")],
        _layer(),
        CalendarSettings(),
    )

    assert preview.matched == 0
    assert preview.skipped == 1


def test_captured_identity_is_normalized() -> None:
    preview = events_to_appointments(
        [_event("Session with   Réka  .")],
        _layer(),
        CalendarSettings(),
    )

    assert preview.appointments[0].nickname == "Réka"


def test_ignore_titles_are_kept_as_ignored() -> None:
    preview = events_to_appointments(
        [_event("Block")],
        _layer(["(nickname)"]),
        CalendarSettings(ignore_titles=r"^block$"),
    )

    appointment = preview.appointments[0]

    assert appointment.status.value == "ignored"
    assert appointment.link_source.value == "ignored"


def test_patterns_are_tried_in_order() -> None:
    preview = events_to_appointments(
        [_event("Session with Dr. Anna.")],
        _layer(["Session with (nickname).", "Session with Dr. (nickname)."]),
        CalendarSettings(),
    )

    assert preview.appointments[0].nickname == "Dr. Anna"


def test_appointments_are_sorted_by_start() -> None:
    tz = ZoneInfo("Europe/Budapest")
    later = _event(
        "Session with Béla.",
        start=datetime(2026, 10, 25, 15, 0, tzinfo=tz),
    )
    earlier = _event(
        "Session with Anna.",
        start=datetime(2026, 10, 25, 9, 0, tzinfo=tz),
    )

    preview = events_to_appointments([later, earlier], _layer(), CalendarSettings())

    assert [item.nickname for item in preview.appointments] == ["Anna", "Béla"]


def test_fixture_events_match_the_default_catch_all_pattern() -> None:
    from bunnypsych.providers.mock import MockProvider

    provider = MockProvider(FIXTURE)
    events = provider.fetch_events("mock-demo", date(2026, 9, 1), date(2026, 10, 31))

    preview = events_to_appointments(
        events,
        _layer(["(nickname)"]),
        CalendarSettings(ignore_titles=r"^(block|hold|busy|unavailable|szünet|ebéd)$"),
    )

    assert preview.fetched == 19
    assert preview.matched == 19
    assert sum(1 for item in preview.appointments if item.status.value == "ignored") == 2
