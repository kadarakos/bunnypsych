"""Overview: ingest a date range from the mock calendar."""

from __future__ import annotations

from datetime import date

import streamlit as st
from pydantic import ValidationError

from bunnypsych.config import mock_calendar_path
from bunnypsych.ingestion import ingest_appointments
from bunnypsych.matching import unresolved_appointments
from bunnypsych.mocks.calendar import load_mock_calendar, to_appointments
from bunnypsych.models import Appointment, AppointmentStatus
from bunnypsych.ui.common import flash
from bunnypsych.vault import Vault


def _load_events(vault: Vault) -> list[Appointment]:
    calendar = load_mock_calendar(mock_calendar_path())
    return to_appointments(
        calendar,
        noise_tokens=vault.settings.calendar.nickname_noise,
        ignore_pattern=vault.settings.calendar.ignore_titles,
    )


def _default_period(appointments: list[Appointment]) -> tuple[date, date]:
    if not appointments:
        return date.today(), date.today()
    return (
        min(appointment.local_date for appointment in appointments),
        max(appointment.local_date for appointment in appointments),
    )


def render(vault: Vault) -> None:
    st.title("Overview")
    st.caption("Ingest the mock calendar, resolve nicknames, then generate invoices.")

    counts = vault.counts()
    unresolved = unresolved_appointments(vault.data.appointments)
    columns = st.columns(4)
    columns[0].metric("Clients", counts["clients"])
    columns[1].metric("Appointments", counts["appointments"])
    columns[2].metric("Needs a client", len(unresolved))
    columns[3].metric("Invoices", counts["invoices"])

    if unresolved:
        st.warning(
            f"{len(unresolved)} appointment{'s' if len(unresolved) != 1 else ''} still "
            "need a client. Open **Inbox** before generating invoices."
        )
    elif vault.data.appointments:
        st.success("Every ingested appointment is matched or intentionally ignored.")

    st.divider()
    st.subheader("Ingest mock calendar")
    st.caption(
        "Choose the date range, uncheck anything that should not enter the vault, then ingest. "
        "Ignored titles stay in the fixture but are skipped by default."
    )

    path = mock_calendar_path()
    try:
        appointments = _load_events(vault)
    except (OSError, ValidationError, ValueError) as exc:
        st.error(f"Could not load the mock calendar: {exc}")
        return

    default_start, default_end = _default_period(appointments)
    left, right = st.columns(2)
    start = left.date_input("From", value=default_start, key="ingest_from")
    end = right.date_input("To", value=default_end, key="ingest_to")

    if start > end:
        st.error("The start date must be on or before the end date.")
        return

    in_range = sorted(
        (item for item in appointments if start <= item.local_date <= end),
        key=lambda item: item.start,
    )
    if not in_range:
        st.info("No mock events fall inside that date range.")
        return

    existing_by_event = {
        appointment.event_id: appointment for appointment in vault.data.appointments
    }
    ignored_in_range = sum(1 for item in in_range if item.status is AppointmentStatus.IGNORED)
    st.caption(
        f"{len(in_range)} event{'s' if len(in_range) != 1 else ''} in range · "
        f"{ignored_in_range} ignored by rules"
    )

    header = st.columns([0.7, 1.5, 2.5, 1.1])
    header[0].caption("Include")
    header[1].caption("When")
    header[2].caption("Nickname / title")
    header[3].caption("Vault")

    selected: list[Appointment] = []
    for appointment in in_range:
        existing = existing_by_event.get(appointment.event_id)
        ignored = appointment.status is AppointmentStatus.IGNORED
        invoiced = existing is not None and existing.invoice_id is not None
        columns = st.columns([0.7, 1.5, 2.5, 1.1])
        include = columns[0].checkbox(
            "Include",
            value=not ignored,
            disabled=ignored or invoiced,
            key=f"ingest_include_{appointment.event_id}",
            label_visibility="collapsed",
        )
        if include:
            selected.append(appointment)
        columns[1].write(appointment.start.strftime("%a %d %b · %H:%M"))
        columns[2].markdown(f"**{appointment.nickname}**  \n{appointment.raw_title}")
        if ignored:
            columns[3].caption("ignored")
        elif invoiced:
            columns[3].caption("invoiced")
        elif existing is not None:
            columns[3].caption("in vault")
        else:
            columns[3].caption("new")

    if st.button(
        "Ingest selected",
        type="primary",
        disabled=not selected,
        width="stretch",
    ):
        try:
            summary = ingest_appointments(vault, selected)
        except OSError as exc:
            st.error(f"Could not write the vault: {exc}")
        else:
            if summary.changed:
                parts = [
                    f"{summary.added} added",
                    f"{summary.updated} updated",
                ]
                if summary.skipped_invoiced:
                    parts.append(f"{summary.skipped_invoiced} already invoiced")
                flash("Calendar ingested: " + ", ".join(parts) + ".")
            else:
                flash("Nothing new to ingest in that selection.", "info")
            st.rerun()

    st.caption(f"Source: `{path}`")

    with st.expander("What happens next"):
        st.markdown(
            "1. **Ingest** the selected calendar events into the vault.\n"
            "2. **Resolve** unmatched or ambiguous nicknames in Inbox.\n"
            "3. **Generate** one draft invoice per client in Invoices.\n"
            "4. **Approve** a draft to assign its final invoice number.\n\n"
            "Nothing is sent automatically; PDF and Proton mail drafts come next."
        )
