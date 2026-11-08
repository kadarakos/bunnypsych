"""Nickname-to-client matching rules shared by ingestion and the Inbox."""

from __future__ import annotations

from collections.abc import Iterable

from bunnypsych.models import (
    Appointment,
    AppointmentStatus,
    Client,
    LinkSource,
    utcnow,
)
from bunnypsych.patterns import normalize_name


def client_match_keys(client: Client) -> set[str]:
    keys = {
        normalize_name(client.display_name),
        normalize_name(client.invoice_name),
        *(normalize_name(alias) for alias in client.aliases),
    }
    keys.discard("")
    return keys


def matching_clients(nickname: str, clients: Iterable[Client]) -> list[Client]:
    """Return every active client whose names or aliases match the nickname."""
    key = normalize_name(nickname)
    if not key:
        return []
    return [
        client for client in clients if not client.archived and key in client_match_keys(client)
    ]


def resolve_appointment(appointment: Appointment, clients: Iterable[Client]) -> bool:
    """Apply auto-match rules. Returns True when the link state changed."""
    if appointment.removed or appointment.invoice_id is not None:
        return False
    if (
        appointment.link_source is not LinkSource.AUTO
        or appointment.status is AppointmentStatus.IGNORED
    ):
        return False

    matches = matching_clients(appointment.nickname, clients)
    if len(matches) == 1:
        status, client_id = AppointmentStatus.MATCHED, matches[0].id
    elif matches:
        status, client_id = AppointmentStatus.AMBIGUOUS, None
    else:
        status, client_id = AppointmentStatus.UNMATCHED, None

    if (appointment.status, appointment.client_id) == (status, client_id):
        return False

    appointment.status = status
    appointment.client_id = client_id
    appointment.updated_at = utcnow()
    return True


def rematch_auto(appointments: Iterable[Appointment], clients: Iterable[Client]) -> int:
    """Re-run auto matching without touching manual links, ignores, or invoiced rows."""
    client_list = list(clients)
    changed = 0
    for appointment in appointments:
        if appointment.link_source is LinkSource.AUTO and resolve_appointment(
            appointment, client_list
        ):
            changed += 1
    return changed


def link_appointment(appointment: Appointment, client: Client) -> None:
    """Link an appointment manually; manual links win over later auto matching."""
    appointment.client_id = client.id
    appointment.status = AppointmentStatus.MATCHED
    appointment.link_source = LinkSource.MANUAL
    appointment.updated_at = utcnow()


def ignore_appointment(appointment: Appointment) -> None:
    appointment.client_id = None
    appointment.status = AppointmentStatus.IGNORED
    appointment.link_source = LinkSource.IGNORED
    appointment.updated_at = utcnow()


def unresolved_appointments(appointments: Iterable[Appointment]) -> list[Appointment]:
    return [
        appointment
        for appointment in appointments
        if not appointment.removed
        and appointment.status in (AppointmentStatus.UNMATCHED, AppointmentStatus.AMBIGUOUS)
    ]
