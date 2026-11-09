"""Client directory: add, edit, search, and archive clients."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import streamlit as st
from pydantic import ValidationError

from bunnypsych.intake import intake_to_client_data, parse_intake_pdf
from bunnypsych.models import Client, InvoiceItemKind
from bunnypsych.patterns import normalize_name
from bunnypsych.ui.common import flash, show_validation_error
from bunnypsych.vault import Vault


def _decimal_or_none(value: str) -> Decimal | None:
    text = value.strip().replace(",", ".")
    if not text:
        return None
    try:
        amount = Decimal(text)
    except InvalidOperation as exc:
        raise ValueError("enter a valid amount") from exc
    if not amount.is_finite():
        raise ValueError("enter a valid amount")
    return amount


def _rate_text(value: Decimal | None) -> str:
    return "" if value is None else f"{value:.2f}"


def _kind_from_value(value: str) -> InvoiceItemKind:
    return InvoiceItemKind.FULL if value == "full" else InvoiceItemKind.SLIDING_SCALE


def _money(value: Decimal, vault: Vault) -> str:
    return f"{value:.2f} {vault.settings.billing.currency}"


def _colliding_names(vault: Vault) -> dict[str, list[str]]:
    groups: dict[str, list[str]] = {}
    for client in vault.data.clients:
        if client.archived:
            continue
        keys = {
            normalize_name(client.display_name),
            normalize_name(client.invoice_name),
            *(normalize_name(alias) for alias in client.aliases),
        }
        for key in keys:
            if key:
                groups.setdefault(key, []).append(client.display_name)
    return {key: names for key, names in groups.items() if len(names) > 1}


def _client_form(vault: Vault, client: Client | None, prefix: str) -> None:
    is_new = client is None
    billing = vault.settings.billing

    display_name = client.display_name if client else ""
    invoice_name = client.invoice_name if client else ""
    email = client.email if client else ""
    tax_id = client.tax_id if client else ""
    billing_address = client.billing_address if client else ""
    aliases = "\n".join(client.aliases) if client else ""
    notes = client.notes if client else ""
    default_kind = client.default_item_kind if client else billing.default_item_kind
    full_rate = _rate_text(client.full_rate) if client else ""
    sliding_scale_rate = _rate_text(client.sliding_scale_rate) if client else ""

    with st.form(key=f"{prefix}_form", clear_on_submit=is_new):
        left, right = st.columns([1, 1])
        display_name = left.text_input(
            "Display name",
            value=display_name,
            key=f"{prefix}_display_name",
            help="Used in the app and as the default invoice name.",
        )
        invoice_name = right.text_input(
            "Invoice name",
            value=invoice_name,
            key=f"{prefix}_invoice_name",
            help="Leave blank to use the display name.",
        )

        left, right = st.columns(2)
        email = left.text_input("Email", value=email, key=f"{prefix}_email")
        tax_id = right.text_input("Tax ID", value=tax_id, key=f"{prefix}_tax_id")

        billing_address = st.text_area(
            "Billing address (required for invoices)",
            value=billing_address,
            height=90,
            key=f"{prefix}_billing_address",
        )
        aliases = st.text_area(
            "Nicknames / aliases (one per line)",
            value=aliases,
            height=100,
            key=f"{prefix}_aliases",
            help="Calendar titles are matched against these. Keep them unique when possible.",
        )

        left, middle, right = st.columns(3)
        default_kind_value = left.selectbox(
            "Default invoice item type",
            options=["full", "sliding_scale"],
            index=0 if default_kind == InvoiceItemKind.FULL else 1,
            format_func=lambda value: "Full" if value == "full" else "Sliding scale",
            key=f"{prefix}_default_kind",
        )
        full_rate = middle.text_input(
            "Full rate override",
            value=full_rate,
            placeholder=f"Practice: {billing.full_rate:.2f}",
            key=f"{prefix}_full_rate",
            help="Leave blank to use the practice full rate.",
        )
        sliding_scale_rate = right.text_input(
            "Sliding scale override",
            value=sliding_scale_rate,
            placeholder=f"Practice: {billing.sliding_scale_rate:.2f}",
            key=f"{prefix}_sliding_rate",
            help="Leave blank to use the practice sliding scale rate.",
        )

        notes = st.text_area("Notes", value=notes, height=80, key=f"{prefix}_notes")
        submitted = st.form_submit_button(
            "Add client" if is_new else "Save changes",
            type="primary",
        )

    if not submitted:
        return

    try:
        data: dict[str, Any] = {
            "display_name": display_name,
            "invoice_name": invoice_name,
            "email": email,
            "billing_address": billing_address,
            "tax_id": tax_id,
            "aliases": [line for line in aliases.splitlines() if line.strip()],
            "full_rate": _decimal_or_none(full_rate),
            "sliding_scale_rate": _decimal_or_none(sliding_scale_rate),
            "default_item_kind": _kind_from_value(default_kind_value),
            "notes": notes,
        }
        if client is not None:
            data.update(
                id=client.id,
                archived=client.archived,
                created_at=client.created_at,
            )
        payload = Client(**data)
    except ValidationError as exc:
        show_validation_error(exc)
        return
    except ValueError as exc:
        st.error(str(exc))
        return

    try:
        if client is None:
            vault.add_client(payload)
            flash(f"Client “{payload.display_name}” added.")
        else:
            vault.update_client(payload)
            flash(f"Client “{payload.display_name}” updated.")
    except OSError as exc:
        st.error(f"Could not write the vault: {exc}")
        return
    st.rerun()


def render(vault: Vault) -> None:
    st.title("Clients")
    st.caption(
        "Add the people you bill. Calendar nicknames will be matched against these names "
        "and aliases in the next slice."
    )

    collisions = _colliding_names(vault)
    if collisions:
        st.warning("Some names or aliases are shared by more than one client.")
        with st.expander("Show collisions"):
            for key, names in sorted(collisions.items()):
                st.write(f"**{key}** → {', '.join(names)}")
        st.caption("The matching step will ask you to resolve these instead of guessing.")

    with st.expander("Import from intake PDF", expanded=False):
        uploaded = st.file_uploader("Intake form PDF", type=["pdf"], key="intake_pdf")
        if uploaded is not None:
            try:
                import tempfile

                with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
                    tmp.write(uploaded.getvalue())
                    tmp_path = tmp.name
                intake = parse_intake_pdf(Path(tmp_path))
                data = intake_to_client_data(intake)
                if not intake.has_any_value:
                    st.warning(
                        "No client data found in this PDF. The form looks blank, or the "
                        "text is not selectable (for example a scan without OCR)."
                    )
                elif not data["display_name"]:
                    st.warning("A client name is required before creating a client.")
                    st.json(data)
                else:
                    st.caption("Parsed intake data")
                    st.json(data)
                    if st.button(
                        "Create client from intake", type="primary", key="create_from_intake"
                    ):
                        try:
                            client = Client(
                                display_name=data["display_name"],
                                invoice_name=data["invoice_name"] or data["display_name"],
                                email=data["email"],
                                billing_address=data["billing_address"],
                                notes=data["notes"],
                            )
                            vault.add_client(client)
                            flash(f"Client '{client.display_name}' added from intake PDF.")
                            st.rerun()
                        except ValidationError as exc:
                            show_validation_error(exc)
                        except OSError as exc:
                            st.error(f"Could not write the vault: {exc}")
            except Exception as exc:
                st.error(f"Failed to parse PDF: {exc}")

    with st.expander("Add a new client", expanded=not vault.data.clients):
        _client_form(vault, None, "new_client")

    st.divider()
    search = st.text_input(
        "Search clients",
        placeholder="Name, alias, or email",
        key="client_search",
    )
    show_archived = st.checkbox("Show archived clients", key="show_archived_clients")

    query = normalize_name(search)
    clients = [client for client in vault.data.clients if show_archived or not client.archived]
    if query:
        clients = [
            client
            for client in clients
            if any(
                query in key
                for key in {
                    normalize_name(client.display_name),
                    normalize_name(client.invoice_name),
                    *(normalize_name(alias) for alias in client.aliases),
                }
            )
            or query in client.email.casefold()
        ]
    clients.sort(key=lambda client: client.display_name.casefold())

    if not clients:
        if vault.data.clients:
            st.info("No clients match this search.")
        else:
            st.info("No clients yet. Add the first one above.")
        return

    st.caption(f"{len(clients)} client{'s' if len(clients) != 1 else ''} shown")
    for client in clients:
        kind = client.default_item_kind
        full_resolved = client.rate_for(InvoiceItemKind.FULL, vault.settings.billing)
        sliding_resolved = client.rate_for(InvoiceItemKind.SLIDING_SCALE, vault.settings.billing)
        label = (
            f"{client.display_name} · {kind.label} · "
            f"{_money(client.rate_for(kind, vault.settings.billing), vault)}"
        )
        with st.expander(label):
            if client.archived:
                st.warning("This client is archived and hidden from the default list.")
            columns = st.columns(3)
            columns[0].metric("Default type", kind.label)
            columns[1].metric("Full rate", _money(full_resolved, vault))
            columns[2].metric("Sliding scale", _money(sliding_resolved, vault))
            if client.email:
                st.caption(f"Email: {client.email}")
            if client.aliases:
                st.caption(f"Aliases: {', '.join(client.aliases)}")

            _client_form(vault, client, f"client_{client.id}")
            if st.button(
                "Restore client" if client.archived else "Archive client",
                key=f"archive_{client.id}",
                width="stretch",
            ):
                try:
                    vault.set_client_archived(client.id, not client.archived)
                except OSError as exc:
                    st.error(f"Could not write the vault: {exc}")
                else:
                    verb = "restored" if client.archived else "archived"
                    flash(f"Client “{client.display_name}” {verb}.")
                    st.rerun()
