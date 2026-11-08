"""Inbox: resolve calendar nicknames before invoicing."""

from __future__ import annotations

import streamlit as st
from pydantic import ValidationError

from bunnypsych.matching import (
    ignore_appointment,
    link_appointment,
    matching_clients,
    rematch_auto,
    unresolved_appointments,
)
from bunnypsych.models import AppointmentStatus, Client, InvoiceItemKind
from bunnypsych.patterns import normalize_name
from bunnypsych.ui.common import flash, show_validation_error
from bunnypsych.vault import Vault


def _kind_from_value(value: str) -> InvoiceItemKind:
    return InvoiceItemKind.FULL if value == "full" else InvoiceItemKind.SLIDING_SCALE


def _save_and_rerun(
    vault: Vault,
    message: str,
    action: str,
    detail: str,
    ref_id: str | None = None,
) -> None:
    try:
        vault.record(action, detail, ref_id)
        vault.save()
    except OSError as exc:
        st.error(f"Could not write the vault: {exc}")
        return
    flash(message)
    st.rerun()


def _quick_create(vault: Vault, unmatched: list) -> None:
    by_key: dict[str, str] = {}
    for appointment in unmatched:
        by_key.setdefault(normalize_name(appointment.nickname), appointment.nickname)
    if not by_key:
        return

    options = sorted(by_key.values(), key=str.casefold)
    with st.expander("Create a missing client", expanded=True):
        st.caption(
            "Creating a client from a calendar nickname links every unresolved event "
            "with that nickname."
        )
        nickname = st.selectbox("Calendar nickname", options, key="inbox_new_nickname")
        left, right = st.columns(2)
        display_name = left.text_input(
            "Display name",
            value=nickname,
            key=f"inbox_new_display_{normalize_name(nickname)}",
        )
        email = right.text_input(
            "Email (optional)",
            value="",
            key=f"inbox_new_email_{normalize_name(nickname)}",
        )
        kind_value = st.selectbox(
            "Default invoice item type",
            options=["full", "sliding_scale"],
            index=0 if vault.settings.billing.default_item_kind is InvoiceItemKind.FULL else 1,
            format_func=lambda value: "Full" if value == "full" else "Sliding scale",
            key=f"inbox_new_kind_{normalize_name(nickname)}",
        )

        if not st.button("Create client and link events", type="primary"):
            return

        aliases = [] if normalize_name(display_name) == normalize_name(nickname) else [nickname]
        try:
            client = Client(
                display_name=display_name,
                email=email,
                aliases=aliases,
                default_item_kind=_kind_from_value(kind_value),
            )
        except ValidationError as exc:
            show_validation_error(exc)
            return

        targets = [
            appointment
            for appointment in unmatched
            if normalize_name(appointment.nickname) == normalize_name(nickname)
        ]
        try:
            vault.add_client(client)
            for appointment in targets:
                link_appointment(appointment, client)
            vault.record(
                "appointments_linked",
                f"{len(targets)} event(s) linked to {client.display_name}",
                client.id,
            )
            vault.save()
        except OSError as exc:
            st.error(f"Could not write the vault: {exc}")
            return

        flash(
            f"Client “{client.display_name}” created and "
            f"{len(targets)} event{'s' if len(targets) != 1 else ''} linked."
        )
        st.rerun()


def _resolve_one(vault: Vault, appointment, active_clients: list, unresolved: list) -> None:
    ambiguous = appointment.status is AppointmentStatus.AMBIGUOUS
    candidates = (
        matching_clients(appointment.nickname, vault.data.clients) if ambiguous else active_clients
    )

    with st.container(border=True):
        columns = st.columns([2.4, 1.2])
        columns[0].markdown(f"**{appointment.nickname}**")
        columns[0].caption(f"{appointment.start:%a %d %b %Y · %H:%M} · “{appointment.raw_title}”")
        columns[1].caption("ambiguous" if ambiguous else "no match")

        if ambiguous:
            st.warning("More than one client matches this nickname. Choose one explicitly.")
        elif not candidates:
            st.info("No active clients yet. Create the missing client above.")

        if not candidates:
            if st.button(
                "Ignore appointment",
                key=f"inbox_ignore_{appointment.id}",
                width="stretch",
            ):
                ignore_appointment(appointment)
                _save_and_rerun(
                    vault,
                    "Appointment ignored.",
                    "appointment_ignored",
                    appointment.raw_title,
                    appointment.id,
                )
            return

        selected_id = st.selectbox(
            "Link to client",
            options=[client.id for client in candidates],
            format_func=lambda client_id: next(
                (
                    f"{client.display_name} ({client.email})"
                    if client.email
                    else client.display_name
                    for client in candidates
                    if client.id == client_id
                ),
                client_id,
            ),
            key=f"inbox_client_{appointment.id}",
        )

        same_nickname = [
            item
            for item in unresolved
            if normalize_name(item.nickname) == normalize_name(appointment.nickname)
        ]
        apply_all = False
        if len(same_nickname) > 1:
            apply_all = st.checkbox(
                f"Apply to all {len(same_nickname)} unresolved events with this nickname",
                value=not ambiguous,
                key=f"inbox_apply_all_{appointment.id}",
            )

        link_column, ignore_column = st.columns(2)
        if link_column.button(
            "Link selected client",
            key=f"inbox_link_{appointment.id}",
            type="primary",
            width="stretch",
        ):
            client = vault.get_client(selected_id)
            if client is None:
                st.error("That client no longer exists.")
                return
            targets = same_nickname if apply_all else [appointment]
            for item in targets:
                link_appointment(item, client)
            _save_and_rerun(
                vault,
                f"{len(targets)} appointment{'s' if len(targets) != 1 else ''} linked "
                f"to “{client.display_name}”.",
                "appointments_linked",
                f"{len(targets)} event(s) linked to {client.display_name}",
                client.id,
            )
        if ignore_column.button(
            "Ignore appointment",
            key=f"inbox_ignore_{appointment.id}",
            width="stretch",
        ):
            ignore_appointment(appointment)
            _save_and_rerun(
                vault,
                "Appointment ignored.",
                "appointment_ignored",
                appointment.raw_title,
                appointment.id,
            )


def render(vault: Vault) -> None:
    st.title("Inbox")
    st.caption("Resolve unmatched and ambiguous calendar nicknames before invoicing.")

    unresolved = sorted(
        unresolved_appointments(vault.data.appointments),
        key=lambda appointment: appointment.start,
    )
    unmatched = [
        appointment
        for appointment in unresolved
        if appointment.status is AppointmentStatus.UNMATCHED
    ]
    ambiguous = [
        appointment
        for appointment in unresolved
        if appointment.status is AppointmentStatus.AMBIGUOUS
    ]

    columns = st.columns(3)
    columns[0].metric("Unmatched", len(unmatched))
    columns[1].metric("Ambiguous", len(ambiguous))
    columns[2].metric("Total to resolve", len(unresolved))

    if not unresolved:
        st.success("Nothing to resolve. Ingest a calendar range on Overview, or generate invoices.")
        return

    if st.button("Re-run automatic matching", width="stretch"):
        changed = rematch_auto(vault.data.appointments, vault.data.clients)
        if changed:
            _save_and_rerun(
                vault,
                f"Automatic matching updated {changed} appointment{'s' if changed != 1 else ''}.",
                "matching_rerun",
                f"{changed} appointment(s) re-linked",
            )
        flash("Automatic matching made no changes.", "info")
        st.rerun()

    _quick_create(vault, unmatched)

    st.divider()
    st.subheader("Needs attention")
    active_clients = sorted(
        (client for client in vault.data.clients if not client.archived),
        key=lambda client: client.display_name.casefold(),
    )
    for appointment in unresolved:
        _resolve_one(vault, appointment, active_clients, unresolved)
