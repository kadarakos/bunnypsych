"""Invoices: generate drafts, review, and approve them."""

from __future__ import annotations

from datetime import date, timedelta

import streamlit as st

from bunnypsych.invoicing import (
    approve_invoice,
    generate_draft_invoices,
    invoice_generation_issues,
    unbilled_appointments,
)
from bunnypsych.matching import unresolved_appointments
from bunnypsych.models import Invoice, InvoiceStatus
from bunnypsych.ui.common import flash
from bunnypsych.vault import Vault
try:
    from bunnypsych.pdf import invoice_pdf_bytes
except Exception:  # pragma: no cover
    invoice_pdf_bytes = None  # type: ignore



def _default_period(vault: Vault) -> tuple[date, date]:
    unbilled = unbilled_appointments(vault)
    if unbilled:
        return (
            min(appointment.local_date for appointment in unbilled),
            max(appointment.local_date for appointment in unbilled),
        )
    today = date.today()
    last_month_end = today.replace(day=1) - timedelta(days=1)
    return last_month_end.replace(day=1), last_month_end


def _item_rows(invoice: Invoice) -> list[dict[str, str]]:
    return [
        {
            "Date": item.date.isoformat(),
            "Description": item.description,
            "Type": item.kind.label,
            "Qty": f"{item.quantity:g}",
            "Unit": f"{item.unit_price:.2f}",
            "Amount": f"{item.amount:.2f}",
        }
        for item in invoice.items
    ]


def _show_invoice(vault: Vault, invoice: Invoice, *, draft: bool) -> None:
    if draft:
        label = f"Draft · {invoice.buyer.name} · {invoice.total:.2f} {invoice.currency}"
    else:
        number = invoice.number or "Approved"
        label = f"{number} · {invoice.buyer.name} · {invoice.total:.2f} {invoice.currency}"

    with st.expander(label):
        st.caption(
            f"Period {invoice.period_start} – {invoice.period_end} · "
            f"issued {invoice.issue_date} · due {invoice.due_date}"
        )
        st.dataframe(_item_rows(invoice), hide_index=True, width="stretch")
        totals = (
            f"Subtotal **{invoice.subtotal:.2f} {invoice.currency}** · "
            f"VAT {invoice.vat_rate:g}% **{invoice.vat_amount:.2f}** · "
            f"Total **{invoice.total:.2f} {invoice.currency}**"
        )
        st.markdown(totals)
        if invoice.notes:
            st.caption(invoice.notes)

        if draft:
            st.caption("The final number is assigned only when you approve this draft.")
            if st.button(
                "Approve invoice",
                key=f"approve_{invoice.id}",
                type="primary",
                width="stretch",
            ):
                try:
                    approved = approve_invoice(vault, invoice.id)
                except (OSError, ValueError) as exc:
                    st.error(str(exc))
                else:
                    flash(f"Invoice {approved.number} approved.")
                    st.rerun()
        elif invoice.approved_at is not None:
            st.caption(
                f"Approved {invoice.approved_at:%Y-%m-%d %H:%M} UTC. "
                "Approved invoices are immutable."
            )
            if invoice_pdf_bytes is not None:
                try:
                    pdf_bytes = invoice_pdf_bytes(invoice, vault.settings)
                    filename = f"invoice_{invoice.number or invoice.id}.pdf"
                    st.download_button(
                        "Download PDF",
                        data=pdf_bytes,
                        file_name=filename,
                        mime="application/pdf",
                        key=f"pdf_{invoice.id}",
                        width="stretch",
                    )
                except Exception as exc:
                    st.caption(f"PDF generation unavailable: {exc}")
            else:
                st.caption("PDF generation not available.")


def render(vault: Vault) -> None:
    st.title("Invoices")
    st.caption("One draft per client, using their default item type and rate.")

    unbilled = unbilled_appointments(vault)
    drafts = [invoice for invoice in vault.data.invoices if invoice.status is InvoiceStatus.DRAFT]
    approved = [
        invoice for invoice in vault.data.invoices if invoice.status is InvoiceStatus.APPROVED
    ]
    unresolved = unresolved_appointments(vault.data.appointments)

    columns = st.columns(3)
    columns[0].metric("Unbilled sessions", len(unbilled))
    columns[1].metric("Draft invoices", len(drafts))
    columns[2].metric("Approved invoices", len(approved))

    if unresolved:
        st.warning(
            f"{len(unresolved)} appointment{'s' if len(unresolved) != 1 else ''} still "
            "need a client. They are not included until you resolve them in **Inbox**."
        )

    st.divider()
    st.subheader("Invoice run")
    default_start, default_end = _default_period(vault)
    left, right = st.columns(2)
    start = left.date_input("Period start", value=default_start, key="invoice_period_start")
    end = right.date_input("Period end", value=default_end, key="invoice_period_end")
    valid_period = start <= end
    if not valid_period:
        st.error("The period start must be on or before the end date.")

    sessions = unbilled_appointments(vault, start, end) if valid_period else []
    if valid_period and not sessions:
        st.info("No unbilled matched sessions in that period.")
    elif sessions:
        rows: list[dict[str, str]] = []
        expected = 0
        for appointment in sessions:
            client = vault.get_client(appointment.client_id or "")
            if client is None:
                continue
            kind = client.default_item_kind
            rate = client.rate_for(kind, vault.settings.billing)
            expected += rate
            rows.append(
                {
                    "Client": client.display_name,
                    "Date": appointment.local_date.isoformat(),
                    "Nickname": appointment.nickname,
                    "Type": kind.label,
                    "Rate": f"{rate:.2f}",
                }
            )
        st.dataframe(rows, hide_index=True, width="stretch")
        st.caption(
            f"{len(rows)} session{'s' if len(rows) != 1 else ''} · "
            f"{expected:.2f} {vault.settings.billing.currency} before VAT. "
            "Change a client's default type or rate under Clients."
        )
        affected = []
        seen: set[str] = set()
        for appointment in sessions:
            cid = appointment.client_id or ""
            if cid and cid not in seen and (client := vault.get_client(cid)) is not None:
                seen.add(cid)
                affected.append(client)
        issues = invoice_generation_issues(vault, affected)
        if issues:
            st.error(
                "Cannot generate complete invoices until required details are set (DE):\n\n"
                + "\n".join(f"- {issue}" for issue in issues)
            )
        if st.button(
            "Generate draft invoices",
            type="primary",
            width="stretch",
            disabled=bool(issues),
        ):
            try:
                created = generate_draft_invoices(vault, start, end)
            except (OSError, ValueError) as exc:
                st.error(str(exc))
            else:
                flash(f"Created {len(created)} draft invoice{'s' if len(created) != 1 else ''}.")
                st.rerun()

    st.divider()
    st.subheader("Draft invoices")
    if not drafts:
        st.info("No draft invoices yet. Generate a run above.")
    else:
        for invoice in sorted(drafts, key=lambda item: item.buyer.name.casefold()):
            _show_invoice(vault, invoice, draft=True)

    st.divider()
    st.subheader("Approved invoices")
    if not approved:
        st.info("No approved invoices yet.")
    else:
        for invoice in sorted(
            approved,
            key=lambda item: item.approved_at or item.created_at,
            reverse=True,
        ):
            _show_invoice(vault, invoice, draft=False)
