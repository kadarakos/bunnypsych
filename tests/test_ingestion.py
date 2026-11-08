from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from bunnypsych.ingestion import ingest_appointments
from bunnypsych.matching import link_appointment
from bunnypsych.models import (
    Appointment,
    AppointmentStatus,
    Client,
    LinkSource,
)
from bunnypsych.vault import Vault

FIXTURE = Path(__file__).resolve().parents[1] / "data" / "mock_calendar.json"
PASSPHRASE = "correct horse battery staple"


def make_appointment(nickname: str, **overrides) -> Appointment:
    data: dict[str, Any] = {
        "event_id": overrides.pop("event_id", f"evt-{nickname}"),
        "nickname": nickname,
        "raw_title": nickname,
        "start": datetime(2026, 9, 1, 9, tzinfo=UTC),
    }
    data.update(overrides)
    return Appointment(**data)


def make_vault(tmp_path: Path) -> Vault:
    return Vault.create(tmp_path / "vault.bpv", PASSPHRASE)


def test_ingest_matches_and_is_idempotent(tmp_path: Path) -> None:
    vault = make_vault(tmp_path)
    anna = vault.add_client(Client(display_name="Kovács Anna", aliases=["Anna"]))
    incoming = [
        make_appointment("Anna", event_id="a1"),
        make_appointment(
            "Anna",
            event_id="a2",
            start=datetime(2026, 9, 8, 9, tzinfo=UTC),
        ),
        make_appointment(
            "Block",
            event_id="block",
            status=AppointmentStatus.IGNORED,
            link_source=LinkSource.IGNORED,
        ),
        make_appointment("Unknown", event_id="unknown"),
    ]

    summary = ingest_appointments(vault, incoming)

    assert summary.added == 4
    assert summary.updated == 0
    assert summary.skipped_invoiced == 0
    assert len(vault.data.appointments) == 4
    stored = {appointment.event_id: appointment for appointment in vault.data.appointments}
    assert stored["a1"].status is AppointmentStatus.MATCHED
    assert stored["a1"].client_id == anna.id
    assert stored["a2"].status is AppointmentStatus.MATCHED
    assert stored["block"].status is AppointmentStatus.IGNORED
    assert stored["block"].link_source is LinkSource.IGNORED
    assert stored["unknown"].status is AppointmentStatus.UNMATCHED

    summary = ingest_appointments(vault, incoming)

    assert summary.added == 0
    assert summary.updated == 4
    assert len(vault.data.appointments) == 4


def test_reingest_preserves_manual_links_even_for_newly_ignored_title(tmp_path: Path) -> None:
    vault = make_vault(tmp_path)
    anna = vault.add_client(Client(display_name="Kovács Anna", aliases=["Anna"]))
    appointment = make_appointment("Anna", event_id="manual")
    ingest_appointments(vault, [appointment])
    link_appointment(appointment, anna)

    incoming = make_appointment(
        "Block",
        event_id="manual",
        raw_title="Block",
        status=AppointmentStatus.IGNORED,
        link_source=LinkSource.IGNORED,
    )
    summary = ingest_appointments(vault, [incoming])

    assert summary.updated == 1
    assert appointment.raw_title == "Block"
    assert appointment.nickname == "Block"
    assert appointment.status is AppointmentStatus.MATCHED
    assert appointment.client_id == anna.id
    assert appointment.link_source is LinkSource.MANUAL


def test_already_invoiced_appointment_is_never_changed(tmp_path: Path) -> None:
    vault = make_vault(tmp_path)
    appointment = make_appointment(
        "Anna",
        event_id="invoiced",
        status=AppointmentStatus.MATCHED,
        client_id="cli_existing",
        invoice_id="inv_existing",
    )
    vault.data.appointments.append(appointment)
    incoming = make_appointment("Different", event_id="invoiced", raw_title="Different")

    summary = ingest_appointments(vault, [incoming])

    assert summary.skipped_invoiced == 1
    assert appointment.raw_title == "Anna"
    assert appointment.invoice_id == "inv_existing"


def test_ingestion_resolves_matched_unknown_and_ambiguous_rows(tmp_path: Path) -> None:
    vault = make_vault(tmp_path)
    vault.add_client(Client(display_name="Béla"))
    vault.add_client(Client(display_name="Kovács Anna", aliases=["Anna"]))
    vault.add_client(Client(display_name="Nagy Anna", aliases=["Anna"]))

    # Representative appointments with extracted/clean identities (patterns do extraction).
    appointments = [
        make_appointment("Béla", event_id="e1"),
        make_appointment("Béla", event_id="e2"),
        make_appointment("Béla", event_id="e3"),
        make_appointment("Kovács Anna", event_id="e4"),
        make_appointment("Nagy Anna", event_id="e5"),
        make_appointment("Nagy Anna", event_id="e6"),
        make_appointment("Anna", event_id="e7"),
        make_appointment("Anna", event_id="e8"),
        make_appointment("Anna", event_id="e9"),
        make_appointment("Unknown", event_id="e10"),
        make_appointment("Unknown2", event_id="e11"),
        make_appointment("Unknown3", event_id="e12"),
        make_appointment("Unknown4", event_id="e13"),
        make_appointment("Unknown5", event_id="e14"),
        make_appointment("Unknown6", event_id="e15"),
        make_appointment("Unknown7", event_id="e16"),
        make_appointment("Unknown8", event_id="e17"),
        make_appointment("Block", event_id="b1", status=AppointmentStatus.IGNORED, link_source=LinkSource.IGNORED),
        make_appointment("Block", event_id="b2", status=AppointmentStatus.IGNORED, link_source=LinkSource.IGNORED),
    ]

    summary = ingest_appointments(vault, appointments)

    assert summary.added == 19
    by_status = {
        status: sum(1 for item in vault.data.appointments if item.status is status)
        for status in AppointmentStatus
    }
    assert by_status[AppointmentStatus.IGNORED] == 2
    assert by_status[AppointmentStatus.MATCHED] == 6
    assert by_status[AppointmentStatus.AMBIGUOUS] == 3
    assert by_status[AppointmentStatus.UNMATCHED] == 8
