"""Import mock calendar events into the vault without duplicating them."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from bunnypsych.matching import ignore_appointment, resolve_appointment
from bunnypsych.models import Appointment, AppointmentStatus, LinkSource, utcnow
from bunnypsych.vault import Vault


@dataclass(frozen=True)
class IngestSummary:
    added: int = 0
    updated: int = 0
    skipped_invoiced: int = 0

    @property
    def changed(self) -> int:
        return self.added + self.updated


def ingest_appointments(vault: Vault, appointments: Iterable[Appointment]) -> IngestSummary:
    """Upsert appointments by stable event id, preserving manual decisions.

    Already invoiced events are never changed. New events are matched
    automatically; existing auto links are recomputed.
    """
    existing = {appointment.event_id: appointment for appointment in vault.data.appointments}
    added = 0
    updated = 0
    skipped = 0

    for incoming in appointments:
        current = existing.get(incoming.event_id)
        if current is None:
            if incoming.status is not AppointmentStatus.IGNORED:
                resolve_appointment(incoming, vault.data.clients)
            vault.data.appointments.append(incoming)
            existing[incoming.event_id] = incoming
            added += 1
            continue

        if current.invoice_id is not None:
            skipped += 1
            continue

        current.raw_title = incoming.raw_title
        current.nickname = incoming.nickname
        current.start = incoming.start
        current.end = incoming.end
        current.updated_at = utcnow()

        if current.link_source is LinkSource.AUTO:
            if incoming.status is AppointmentStatus.IGNORED:
                ignore_appointment(current)
            else:
                resolve_appointment(current, vault.data.clients)
        updated += 1

    if added or updated:
        vault.record(
            "calendar_ingested",
            f"{added} added, {updated} updated, {skipped} already invoiced",
        )
        vault.save()

    return IngestSummary(added=added, updated=updated, skipped_invoiced=skipped)
