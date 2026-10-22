from __future__ import annotations

from pathlib import Path

from bunnypsych.mocks.calendar import (
    MockCalendar,
    MockCalendarEvent,
    load_mock_calendar,
    mock_event_id,
    to_appointments,
)

FIXTURE = Path(__file__).resolve().parents[1] / "data" / "mock_calendar.json"


def test_load_fixture() -> None:
    calendar = load_mock_calendar(FIXTURE)

    assert calendar.calendar_id == "mock-demo"
    assert calendar.timezone == "Europe/Budapest"
    assert len(calendar.events) == 19


def test_fixture_has_known_unknown_and_collision_titles() -> None:
    calendar = load_mock_calendar(FIXTURE)
    titles = [event.title for event in calendar.events]

    assert "Béla" in titles
    assert "Kovács Anna" in titles
    assert "Nagy Anna" in titles
    assert titles.count("Anna") == 2
    assert "Dávid" in titles
    assert "Réka (online)" in titles


def test_to_appointments_parses_nicknames_and_keeps_ignored() -> None:
    calendar = load_mock_calendar(FIXTURE)
    appointments = to_appointments(calendar)

    assert len(appointments) == 19
    assert sum(1 for item in appointments if item.status.value == "ignored") == 2

    by_title = {item.raw_title: item for item in appointments}
    assert by_title["Confirmed: Béla"].nickname == "Béla"
    assert by_title["Eszter | Zoom"].nickname == "Eszter"
    assert by_title["Dávid (50 min)"].nickname == "Dávid"
    assert by_title["Eszter - first session"].nickname == "Eszter"
    assert by_title["Block"].nickname == "Block"


def test_event_ids_are_stable_and_idempotent() -> None:
    calendar = load_mock_calendar(FIXTURE)

    first = to_appointments(calendar)
    second = to_appointments(calendar)

    assert [item.event_id for item in first] == [item.event_id for item in second]
    assert len({item.event_id for item in first}) == len(first)


def test_naive_times_receive_calendar_timezone() -> None:
    calendar = MockCalendar(
        timezone="Europe/Budapest",
        events=[
            MockCalendarEvent(title="Anna", start="2026-09-01T09:00:00"),
        ],
    )

    appointment = to_appointments(calendar)[0]

    assert appointment.start.tzinfo is not None
    assert appointment.end is None
    assert appointment.duration_minutes is None


def test_mock_event_id_changes_with_start() -> None:
    first = MockCalendarEvent(title="Anna", start="2026-09-01T09:00:00+02:00")
    second = MockCalendarEvent(title="Anna", start="2026-09-02T09:00:00+02:00")

    assert mock_event_id("mock-demo", first) != mock_event_id("mock-demo", second)
