"""Overview: fetch configured calendar layers and ingest selected sessions."""

from __future__ import annotations

from datetime import date, timedelta

import streamlit as st

from bunnypsych.calendar_sync import LayerPreview, events_to_appointments
from bunnypsych.ingestion import ingest_appointments
from bunnypsych.matching import unresolved_appointments
from bunnypsych.models import Appointment, AppointmentStatus
from bunnypsych.providers import PROVIDER_LABELS, build_provider, provider_account
from bunnypsych.providers.base import ProviderError
from bunnypsych.ui.common import flash
from bunnypsych.vault import Vault

_PREVIEW_KEY = "calendar_preview"


def _default_period(vault: Vault) -> tuple[date, date]:
    calendar = vault.settings.calendar
    today = date.today()
    return (
        today - timedelta(days=calendar.lookback_days),
        today + timedelta(days=calendar.lookahead_days),
    )


def _signature(start: date, end: date, vault: Vault, layer_id: str) -> tuple:
    calendar = vault.settings.calendar
    layer = next((item for item in calendar.layers if item.id == layer_id), None)
    layer_sig = None
    if layer is not None:
        layer_sig = (
            layer.id,
            layer.provider,
            layer.calendar_id,
            layer.timezone,
            tuple(layer.patterns),
        )
    return (
        start.isoformat(),
        end.isoformat(),
        calendar.ignore_titles,
        calendar.ignore_all_day,
        calendar.timezone,
        layer_id,
        layer_sig,
    )


def _fetch(
    vault: Vault, start: date, end: date, *, layer_id: str
) -> tuple[list[LayerPreview], list[str]]:
    previews: list[LayerPreview] = []
    errors: list[str] = []
    calendar = vault.settings.calendar
    layer = next((item for item in calendar.layers if item.id == layer_id), None)
    if layer is None:
        return previews, [f"Calendar layer not found: {layer_id}"]

    try:
        provider = build_provider(
            layer.provider,
            vault.settings,
            timezone=layer.timezone or calendar.timezone,
        )
        events = provider.fetch_events(layer.calendar_id, start, end)
        previews.append(events_to_appointments(events, layer, calendar))
        refreshed = provider_account(provider)
        if refreshed is not None and refreshed != calendar.google_account:
            calendar.google_account = refreshed
            vault.save()
    except (ProviderError, OSError, ValueError) as exc:
        errors.append(f"{layer.label}: {exc}")
    return previews, errors


def _flatten(previews: list[LayerPreview]) -> list[tuple[LayerPreview, Appointment]]:
    rows: list[tuple[LayerPreview, Appointment]] = []
    seen: set[str] = set()
    for preview in previews:
        for appointment in preview.appointments:
            if appointment.event_id in seen:
                continue
            seen.add(appointment.event_id)
            rows.append((preview, appointment))
    return rows


def _render_preview(
    vault: Vault,
    previews: list[LayerPreview],
    errors: list[str],
    *,
    start: date,
    end: date,
) -> None:
    for error in errors:
        st.warning(error)

    fetched = sum(preview.fetched for preview in previews)
    rows = _flatten(previews)
    skipped = sum(preview.skipped for preview in previews)
    matched = len(rows)

    columns = st.columns(3)
    columns[0].metric("Events fetched", fetched)
    columns[1].metric("Matched patterns", matched)
    columns[2].metric("Skipped", skipped)

    if not rows:
        st.info(
            "No events matched the configured title patterns in this range. "
            "Check the patterns under **Settings → Calendar**."
        )
        return

    existing_by_event = {
        appointment.event_id: appointment for appointment in vault.data.appointments
    }

    header = st.columns([0.6, 1.6, 1.6, 2.2, 1.2, 0.9])
    for column, label in zip(
        header,
        ("Include", "When", "Nickname", "Calendar title", "Layer", "Vault"),
        strict=True,
    ):
        column.caption(label)

    selected: list[Appointment] = []
    for preview, appointment in rows:
        existing = existing_by_event.get(appointment.event_id)
        ignored = appointment.status is AppointmentStatus.IGNORED
        invoiced = existing is not None and existing.invoice_id is not None
        columns = st.columns([0.6, 1.6, 1.6, 2.2, 1.2, 0.9])
        include = columns[0].checkbox(
            "Include",
            value=not ignored,
            disabled=ignored or invoiced,
            key=f"sync_include_{preview.layer.id}_{appointment.event_id}",
            label_visibility="collapsed",
        )
        if include:
            selected.append(appointment)
        columns[1].write(appointment.start.strftime("%a %d %b · %H:%M"))
        columns[2].markdown(f"**{appointment.nickname}**")
        columns[3].write(appointment.raw_title)
        columns[4].caption(preview.layer.label)
        if ignored:
            columns[5].caption("ignored")
        elif invoiced:
            columns[5].caption("invoiced")
        elif existing is not None:
            columns[5].caption("in vault")
        else:
            columns[5].caption("new")

    st.caption(
        f"Window {start.isoformat()} → {end.isoformat()} · selected events are upserted by "
        "their provider event id, so re-syncing updates instead of duplicating."
    )

    if st.button(
        "Ingest selected",
        type="primary",
        disabled=not selected,
        width="stretch",
        key="sync_ingest",
    ):
        try:
            summary = ingest_appointments(vault, selected)
        except OSError as exc:
            st.error(f"Could not write the vault: {exc}")
        else:
            if summary.changed:
                parts = [f"{summary.added} added", f"{summary.updated} updated"]
                if summary.skipped_invoiced:
                    parts.append(f"{summary.skipped_invoiced} already invoiced")
                flash("Calendar ingested: " + ", ".join(parts) + ".")
            else:
                flash("Nothing new to ingest in that selection.", "info")
            st.session_state.pop(_PREVIEW_KEY, None)
            st.rerun()

    if st.button("Clear fetched events", key="sync_clear"):
        st.session_state.pop(_PREVIEW_KEY, None)
        st.rerun()


def render(vault: Vault) -> None:
    st.caption("Fetch the configured calendar layers, review matched sessions, then ingest them.")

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
    st.subheader("Sync calendars")

    layers = vault.settings.calendar.layers
    if not layers:
        st.info("No calendar layers configured. Add one under **Settings → Calendar**.")
        return

    layer_options = {
        f"{layer.label} ({PROVIDER_LABELS.get(layer.provider, layer.provider)})": layer.id
        for layer in layers
    }
    labels = list(layer_options)
    current = st.session_state.get("sync_layer_id")
    default_index = 0
    if current in layer_options.values():
        default_index = list(layer_options.values()).index(current)
    chosen_label = st.selectbox(
        "Calendar",
        options=labels,
        index=default_index,
        key="sync_layer_label",
        help="Pick one calendar to fetch and ingest.",
    )
    layer_id = layer_options[chosen_label]
    st.session_state["sync_layer_id"] = layer_id

    default_start, default_end = _default_period(vault)
    left, right = st.columns(2)
    start = left.date_input("From", value=default_start, key="sync_from")
    end = right.date_input("To", value=default_end, key="sync_to")
    if start > end:
        st.error("The start date must be on or before the end date.")
        return

    signature = _signature(start, end, vault, layer_id)
    cached = st.session_state.get(_PREVIEW_KEY)
    if isinstance(cached, dict) and cached.get("signature") == signature:
        _render_preview(vault, cached["previews"], cached["errors"], start=start, end=end)
        return

    st.caption("Patterns run on the provider's titles. Events that match no pattern are skipped.")
    if st.button("Fetch events", type="primary", width="stretch", key="sync_fetch"):
        with st.spinner("Fetching calendar events…"):
            previews, errors = _fetch(vault, start, end, layer_id=layer_id)
        st.session_state[_PREVIEW_KEY] = {
            "signature": signature,
            "previews": previews,
            "errors": errors,
        }
        st.rerun()
