from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from bunnypsych.matching import (
    ignore_appointment,
    link_appointment,
    matching_clients,
    rematch_auto,
    resolve_appointment,
)
from bunnypsych.models import (
    Appointment,
    AppointmentStatus,
    Client,
    LinkSource,
)


def make_appointment(nickname: str, **overrides) -> Appointment:
    data: dict[str, Any] = {
        "event_id": f"evt-{nickname}-{overrides.get('start', datetime(2026, 9, 1, 9, tzinfo=UTC))}",
        "nickname": nickname,
        "start": datetime(2026, 9, 1, 9, tzinfo=UTC),
    }
    data.update(overrides)
    return Appointment(**data)


def test_matching_uses_display_invoice_and_alias_names() -> None:
    client = Client(display_name="Kovács Anna", invoice_name="Kovács Anna M.", aliases=["Anna"])

    assert matching_clients(" Anna ", [client]) == [client]
    assert matching_clients("KOVÁCS ANNA", [client]) == [client]
    assert matching_clients("Kovács Anna M.", [client]) == [client]
    assert matching_clients("Someone else", [client]) == []


def test_archived_clients_are_not_matched() -> None:
    client = Client(display_name="Anna", archived=True)

    assert matching_clients("Anna", [client]) == []


def test_single_match_is_applied_automatically() -> None:
    client = Client(display_name="Anna")
    appointment = make_appointment("Anna")

    assert resolve_appointment(appointment, [client]) is True
    assert appointment.status is AppointmentStatus.MATCHED
    assert appointment.client_id == client.id
    assert appointment.link_source is LinkSource.AUTO
    assert resolve_appointment(appointment, [client]) is False


def test_collision_becomes_ambiguous_instead_of_guessing() -> None:
    first = Client(display_name="Kovács Anna", aliases=["Anna"])
    second = Client(display_name="Nagy Anna", aliases=["Anna"])
    appointment = make_appointment("Anna")

    assert resolve_appointment(appointment, [first, second]) is True
    assert appointment.status is AppointmentStatus.AMBIGUOUS
    assert appointment.client_id is None


def test_manual_link_is_sticky_when_a_client_is_added() -> None:
    client = Client(display_name="Kovács Anna", aliases=["Anna"])
    appointment = make_appointment("Anna")
    link_appointment(appointment, client)

    new_client = Client(display_name="Nagy Anna", aliases=["Anna"])
    assert resolve_appointment(appointment, [client, new_client]) is False
    assert appointment.status is AppointmentStatus.MATCHED
    assert appointment.client_id == client.id
    assert appointment.link_source is LinkSource.MANUAL


def test_ignored_appointment_is_sticky() -> None:
    appointment = make_appointment("Block")
    ignore_appointment(appointment)

    assert resolve_appointment(appointment, [Client(display_name="Block")]) is False
    assert appointment.status is AppointmentStatus.IGNORED
    assert appointment.client_id is None
    assert appointment.link_source is LinkSource.IGNORED


def test_rematch_surfaces_new_auto_collision_but_spares_manual_links() -> None:
    first = Client(display_name="Kovács Anna", aliases=["Anna"])
    auto = make_appointment("Anna", event_id="auto")
    manual = make_appointment("Anna", event_id="manual")
    assert resolve_appointment(auto, [first]) is True
    link_appointment(manual, first)

    second = Client(display_name="Nagy Anna", aliases=["Anna"])
    assert rematch_auto([auto, manual], [first, second]) == 1
    assert auto.status is AppointmentStatus.AMBIGUOUS
    assert manual.status is AppointmentStatus.MATCHED
    assert manual.client_id == first.id
