"""Settings page, backed by the encrypted vault."""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import streamlit as st
from pydantic import ValidationError

from bunnypsych.config import mock_calendar_path
from bunnypsych.crypto import MIN_PASSPHRASE_LENGTH
from bunnypsych.models import (
    BillingSettings,
    CalendarSettings,
    InvoiceItemKind,
    MailSettings,
    PracticeSettings,
)
from bunnypsych.ui.common import flash, show_validation_error
from bunnypsych.vault import Vault


def _decimal(value: float | int | str) -> Decimal:
    return Decimal(str(value))


def _save(vault: Vault, action: str, message: str) -> None:
    try:
        vault.record(action)
        vault.save()
    except OSError as exc:
        st.error(f"Could not write the vault: {exc}")
        return
    flash(message)
    st.rerun()


def render(vault: Vault) -> None:
    st.title("Settings")
    st.caption("Everything on this page is stored inside the encrypted vault.")

    practice_tab, billing_tab, calendar_tab, mail_tab, data_tab = st.tabs(
        ["Practice", "Billing", "Calendar", "Mail", "Vault"]
    )

    with practice_tab:
        _practice(vault)
    with billing_tab:
        _billing(vault)
    with calendar_tab:
        _calendar(vault)
    with mail_tab:
        _mail(vault)
    with data_tab:
        _data(vault)


def _practice(vault: Vault) -> None:
    settings = vault.settings.practice
    st.subheader("Practice details")
    st.caption("These appear as the seller on invoices and in email templates.")

    with st.form("practice_settings"):
        name = st.text_input("Practice name", value=settings.name)
        left, right = st.columns(2)
        email = left.text_input("Email", value=settings.email)
        phone = right.text_input("Phone", value=settings.phone)
        address = st.text_area("Address", value=settings.address, height=100)
        left, right = st.columns(2)
        tax_id = left.text_input("Tax ID", value=settings.tax_id)
        footer = st.text_area(
            "Invoice footer",
            value=settings.invoice_footer,
            height=80,
            help="Optional text shown at the bottom of every invoice PDF.",
        )
        st.markdown("**Bank details**")
        left, right = st.columns([2, 1])
        iban = left.text_input(
            "IBAN",
            value=settings.iban,
            key="practice_iban",
            help=(
                "Lowercase and spaces are accepted and normalised to uppercase. "
                "The POC validates the format, not the check digits."
            ),
        )
        bic = right.text_input(
            "BIC",
            value=settings.bic,
            key="practice_bic",
            help="8 or 11 characters, for example GEXAMPLE.",
        )
        submitted = st.form_submit_button("Save practice details", type="primary")

    if submitted:
        try:
            practice = PracticeSettings(
                name=name,
                email=email,
                phone=phone,
                address=address,
                tax_id=tax_id,
                iban=iban,
                bic=bic,
                invoice_footer=footer,
            )
        except ValidationError as exc:
            show_validation_error(exc)
        else:
            vault.data.settings.practice = practice
            _save(vault, "settings_updated", "Practice details saved.")


def _billing(vault: Vault) -> None:
    settings = vault.settings.billing
    st.subheader("Billing defaults")
    st.caption(
        "Invoice items can be **Full** or **Sliding scale**. Clients may override either rate."
    )

    with st.form("billing_settings"):
        left, middle, right = st.columns(3)
        currency = left.text_input("Currency", value=settings.currency, max_chars=3)
        full_rate = middle.number_input(
            "Full rate",
            min_value=0.0,
            value=float(settings.full_rate),
            step=5.0,
            format="%.2f",
        )
        sliding_scale_rate = right.number_input(
            "Sliding scale rate",
            min_value=0.0,
            value=float(settings.sliding_scale_rate),
            step=5.0,
            format="%.2f",
        )

        left, middle, right = st.columns(3)
        billing_unit = left.selectbox(
            "Billing unit",
            options=["session", "hour"],
            index=0 if settings.billing_unit == "session" else 1,
            format_func=lambda value: "Per session" if value == "session" else "Per hour",
        )
        default_kind = middle.selectbox(
            "Default invoice item type",
            options=["full", "sliding_scale"],
            index=0 if settings.default_item_kind == InvoiceItemKind.FULL else 1,
            format_func=lambda value: "Full" if value == "full" else "Sliding scale",
        )
        vat_rate = right.number_input(
            "VAT rate (%)",
            min_value=0.0,
            max_value=100.0,
            value=float(settings.vat_rate),
            step=1.0,
            format="%.2f",
        )

        left, right = st.columns(2)
        payment_terms = left.number_input(
            "Payment terms (days)",
            min_value=0,
            max_value=365,
            value=settings.payment_terms_days,
            step=1,
        )
        service_label = right.text_input("Service label", value=settings.service_label)

        tax_note = st.text_input(
            "VAT / tax note",
            value=settings.tax_note,
            help="Shown on the invoice, for example a tax-exemption statement.",
        )

        left, right = st.columns(2)
        number_format = left.text_input(
            "Invoice number format",
            value=settings.invoice_number_format,
            help="Must contain {year} and {seq}. Example: {year}-{seq:04d}",
        )
        number_prefix = right.text_input("Invoice number prefix", value=settings.invoice_prefix)

        submitted = st.form_submit_button("Save billing defaults", type="primary")

    if submitted:
        try:
            billing = BillingSettings(
                currency=currency,
                full_rate=_decimal(full_rate),
                sliding_scale_rate=_decimal(sliding_scale_rate),
                default_item_kind=(
                    InvoiceItemKind.FULL
                    if default_kind == "full"
                    else InvoiceItemKind.SLIDING_SCALE
                ),
                billing_unit="session" if billing_unit == "session" else "hour",
                vat_rate=_decimal(vat_rate),
                tax_note=tax_note,
                payment_terms_days=int(payment_terms),
                service_label=service_label,
                invoice_number_format=number_format,
                invoice_prefix=number_prefix,
            )
        except ValidationError as exc:
            show_validation_error(exc)
        else:
            vault.data.settings.billing = billing
            _save(vault, "settings_updated", "Billing defaults saved.")


def _calendar(vault: Vault) -> None:
    settings = vault.settings.calendar
    st.subheader("Calendar ingestion")
    st.caption("The mock calendar is active. Google Calendar replaces it behind the same adapter.")

    with st.form("calendar_settings"):
        calendar_ids = st.text_area(
            "Calendar IDs (one per line)",
            value="\n".join(settings.calendar_ids),
            height=90,
            help="Use `primary` for the therapist's own Google calendar.",
        )
        left, right = st.columns(2)
        timezone = left.text_input("Timezone", value=settings.timezone)
        ignore_titles = right.text_input(
            "Ignore title pattern (regex)",
            value=settings.ignore_titles,
            help="Matching events are stored as ignored instead of becoming billable.",
        )

        left, middle, right = st.columns(3)
        ignore_all_day = left.checkbox("Ignore all-day events", value=settings.ignore_all_day)
        lookback = middle.number_input(
            "Look back (days)",
            min_value=1,
            max_value=730,
            value=settings.lookback_days,
            step=1,
        )
        lookahead = right.number_input(
            "Look ahead (days)",
            min_value=0,
            max_value=365,
            value=settings.lookahead_days,
            step=1,
        )

        noise = st.text_area(
            "Nickname noise (one per line)",
            value="\n".join(settings.nickname_noise),
            height=160,
            help="Removed from calendar titles before matching, e.g. “online” or “first session”.",
        )
        submitted = st.form_submit_button("Save calendar settings", type="primary")

    mock_path = mock_calendar_path()
    st.caption(f"Mock calendar file: `{mock_path}`")

    if submitted:
        try:
            ZoneInfo(timezone)
        except ZoneInfoNotFoundError, ValueError:
            st.error(f"Unknown timezone: {timezone}")
            return
        try:
            re.compile(ignore_titles)
        except re.error as exc:
            st.error(f"Invalid ignore pattern: {exc}")
            return

        try:
            calendar = CalendarSettings(
                calendar_ids=[line.strip() for line in calendar_ids.splitlines() if line.strip()],
                ignore_titles=ignore_titles,
                ignore_all_day=ignore_all_day,
                lookback_days=int(lookback),
                lookahead_days=int(lookahead),
                nickname_noise=[line.strip() for line in noise.splitlines() if line.strip()],
                timezone=timezone,
            )
        except ValidationError as exc:
            show_validation_error(exc)
        else:
            vault.data.settings.calendar = calendar
            _save(vault, "settings_updated", "Calendar settings saved.")


def _mail(vault: Vault) -> None:
    settings = vault.settings.mail
    st.subheader("Mail drafts")
    st.caption("The POC writes a local `.eml` file. Proton Bridge is wired up in a later slice.")

    with st.form("mail_settings"):
        mode = st.selectbox(
            "Mail mode",
            options=["eml", "proton_bridge"],
            index=0 if settings.mode == "eml" else 1,
            format_func=lambda value: (
                "Local .eml file (POC)" if value == "eml" else "Proton Mail Bridge draft"
            ),
        )
        left, right = st.columns(2)
        from_name = left.text_input("Sender name", value=settings.from_name)
        from_email = right.text_input("Sender email", value=settings.from_email)

        left, middle, right = st.columns([2, 1, 2])
        imap_host = left.text_input("Bridge IMAP host", value=settings.proton_imap_host)
        imap_port = middle.number_input(
            "Port",
            min_value=1,
            max_value=65535,
            value=settings.proton_imap_port,
            step=1,
        )
        proton_username = right.text_input("Bridge username", value=settings.proton_username)

        subject = st.text_input("Subject template", value=settings.subject_template)
        body = st.text_area("Body template", value=settings.body_template, height=220)
        submitted = st.form_submit_button("Save mail settings", type="primary")

    if submitted:
        try:
            mail = MailSettings(
                mode="eml" if mode == "eml" else "proton_bridge",
                from_name=from_name,
                from_email=from_email,
                proton_imap_host=imap_host,
                proton_imap_port=int(imap_port),
                proton_username=proton_username,
                subject_template=subject,
                body_template=body,
            )
        except ValidationError as exc:
            show_validation_error(exc)
        else:
            vault.data.settings.mail = mail
            _save(vault, "settings_updated", "Mail settings saved.")


def _data(vault: Vault) -> None:
    st.subheader("Encrypted vault")
    st.caption("The whole document is encrypted with AES-256-GCM and your passphrase.")

    try:
        size_kb = vault.path.stat().st_size / 1024
        st.write(f"**File:** `{vault.path}`")
        st.write(f"**Size:** {size_kb:.1f} KB")
    except OSError as exc:
        st.warning(f"Could not read the vault file: {exc}")

    counts = vault.counts()
    st.dataframe(
        [
            {"Entity": "Clients", "Count": counts["clients"]},
            {"Entity": "Appointments", "Count": counts["appointments"]},
            {"Entity": "Invoices", "Count": counts["invoices"]},
        ],
        hide_index=True,
        width="stretch",
    )

    st.download_button(
        "Download encrypted backup",
        data=vault.backup_bytes(),
        file_name=f"bunnypsych-vault-{date.today().isoformat()}.bpv",
        mime="application/octet-stream",
        help="The backup is encrypted with the current passphrase.",
    )

    st.divider()
    st.subheader("Change passphrase")
    with st.form("change_passphrase"):
        new_passphrase = st.text_input("New passphrase", type="password")
        confirm = st.text_input("Confirm new passphrase", type="password")
        submitted = st.form_submit_button("Change passphrase", type="primary")
    if submitted:
        if new_passphrase != confirm:
            st.error("The passphrases do not match.")
        elif len(new_passphrase) < MIN_PASSPHRASE_LENGTH:
            st.error(f"Use at least {MIN_PASSPHRASE_LENGTH} characters.")
        else:
            try:
                vault.change_passphrase(new_passphrase)
            except (ValueError, OSError) as exc:
                st.error(f"Could not change the passphrase: {exc}")
            else:
                flash("Passphrase changed. Older backups still need the old passphrase.")
                st.rerun()

    st.divider()
    st.subheader("Recent activity")
    if vault.data.activity:
        rows = [
            {
                "When": entry.at.strftime("%Y-%m-%d %H:%M"),
                "Action": entry.action,
                "Detail": entry.detail,
            }
            for entry in reversed(vault.data.activity[-10:])
        ]
        st.dataframe(rows, hide_index=True, width="stretch")
    else:
        st.caption("No activity yet.")
