"""Draft invoice generation and approval."""

from __future__ import annotations

from calendar import monthrange
from datetime import date, timedelta
from decimal import Decimal

from bunnypsych.models import (
    Appointment,
    AppointmentStatus,
    BillingSettings,
    Client,
    Invoice,
    InvoiceItem,
    InvoiceStatus,
    PersonSnapshot,
    PracticeSettings,
    utcnow,
)
from bunnypsych.vault import Vault


_VAGUE_SERVICE_LABELS = {"service", "services", "consulting", "beratung", "leistung"}


def _compute_due_date(issue_date: date, billing: BillingSettings) -> date:
    last_day = monthrange(issue_date.year, issue_date.month)[1]
    eom = issue_date.replace(day=last_day)
    return eom + timedelta(days=billing.grace_days)


def missing_practice_invoice_fields(practice: PracticeSettings, billing: BillingSettings) -> list[str]:
    """Required seller/billing fields for a legally complete invoice (e.g. Germany)."""
    missing: list[str] = []
    if not practice.name.strip():
        missing.append("practice name")
    if not practice.address.strip():
        missing.append("practice address")
    if not practice.tax_id.strip():
        missing.append("tax number / VAT ID (Steuernummer or USt-IdNr.)")
    label = (billing.service_label or "").strip()
    if not label:
        missing.append("service description (Settings → Billing → Service label)")
    elif label.casefold() in _VAGUE_SERVICE_LABELS:
        missing.append(
            f"service description is too vague ({label!r}); use a clear description "
            "(e.g. 'Psychotherapy session')"
        )
    if billing.vat_rate == 0 and not (billing.tax_note or "").strip():
        missing.append(
            "VAT/tax legal reference when VAT is 0% (Settings → Billing → VAT / tax note, "
            "e.g. § 19 UStG reference if applicable)"
        )
    return missing


def missing_client_invoice_fields(client: Client) -> list[str]:
    """Required buyer fields for a legally complete invoice."""
    missing: list[str] = []
    name = (client.invoice_name or client.display_name or "").strip()
    if not name:
        missing.append("client name")
    if not (client.billing_address or "").strip():
        missing.append("billing address")
    return missing


def invoice_generation_issues(vault: Vault, clients: list[Client] | None = None) -> list[str]:
    """Human-readable issues that prevent generating complete invoices."""
    issues: list[str] = []
    practice_missing = missing_practice_invoice_fields(vault.settings.practice, vault.settings.billing)
    if practice_missing:
        issues.append("Practice (seller): " + ", ".join(practice_missing))
    for client in clients or []:
        client_missing = missing_client_invoice_fields(client)
        if client_missing:
            issues.append(f"Client {client.display_name!r}: " + ", ".join(client_missing))
    return issues


def unbilled_appointments(
    vault: Vault,
    period_start: date | None = None,
    period_end: date | None = None,
) -> list[Appointment]:
    """Matched, billable appointments that do not have an invoice yet."""
    result: list[Appointment] = []
    for appointment in vault.data.appointments:
        if appointment.removed or appointment.status is not AppointmentStatus.MATCHED:
            continue
        if appointment.client_id is None or appointment.invoice_id is not None:
            continue
        if appointment.billable is False:
            continue
        if period_start is not None and appointment.local_date < period_start:
            continue
        if period_end is not None and appointment.local_date > period_end:
            continue
        client = vault.get_client(appointment.client_id)
        if client is None or client.archived:
            continue
        result.append(appointment)
    return sorted(result, key=lambda appointment: (appointment.start, appointment.id))


def generate_draft_invoices(
    vault: Vault,
    period_start: date,
    period_end: date,
    *,
    issue_date: date | None = None,
) -> list[Invoice]:
    """Create one draft invoice per client for the selected period."""
    if period_end < period_start:
        raise ValueError("The invoice period end must not be before the start.")

    billing = vault.settings.billing
    practice = vault.settings.practice
    issued = issue_date or date.today()
    due = _compute_due_date(issued, billing)

    grouped: dict[str, list[Appointment]] = {}
    for appointment in unbilled_appointments(vault, period_start, period_end):
        client_id = appointment.client_id
        if client_id is not None:
            grouped.setdefault(client_id, []).append(appointment)

    affected_clients = [c for cid in grouped if (c := vault.get_client(cid)) is not None]
    issues = invoice_generation_issues(vault, affected_clients)
    if issues:
        raise ValueError(
            "Cannot generate invoices because required details are missing:\n- "
            + "\n- ".join(issues)
        )

    created: list[Invoice] = []
    for client_id, sessions in grouped.items():
        client = vault.get_client(client_id)
        if client is None:
            continue

        kind = client.default_item_kind
        rate = client.rate_for(kind, billing)
        items = [
            InvoiceItem(
                kind=kind,
                appointment_id=session.id,
                date=session.local_date,
                description=billing.service_label,
                quantity=Decimal("1"),
                unit_price=rate,
            )
            for session in sessions
        ]
        invoice = Invoice(
            client_id=client.id,
            seller=PersonSnapshot(
                name=practice.name or "Practice",
                address=practice.address,
                tax_id=practice.tax_id,
                email=practice.email,
            ),
            buyer=PersonSnapshot(
                name=client.invoice_name or client.display_name,
                address=client.billing_address,
                tax_id=client.tax_id,
                email=client.email,
            ),
            period_start=period_start,
            period_end=period_end,
            issue_date=issued,
            due_date=due,
            currency=billing.currency,
            vat_rate=billing.vat_rate,
            items=items,
            notes=billing.tax_note,
        )

        for session in sessions:
            session.invoice_id = invoice.id
            session.updated_at = utcnow()

        vault.data.invoices.append(invoice)
        created.append(invoice)

    if created:
        vault.record("invoices_generated", f"{len(created)} draft invoice(s)")
        vault.save()
    return created


def next_invoice_number(vault: Vault, year: int) -> tuple[str, int]:
    """Return the next formatted number and its sequence, without consuming it."""
    billing = vault.settings.billing
    sequence = vault.data.invoice_counters.get(str(year), 0) + 1
    try:
        formatted = billing.invoice_number_format.format(year=year, seq=sequence)
    except (KeyError, ValueError) as exc:
        raise ValueError("Invalid invoice number format; check Settings → Billing.") from exc
    return f"{billing.invoice_prefix}{formatted}", sequence


def invoice_completeness_issues(invoice: Invoice) -> list[str]:
    """Required fields for a complete, approvable invoice (e.g. Germany)."""
    issues: list[str] = []
    if not (invoice.seller.name or "").strip():
        issues.append("seller name")
    if not (invoice.seller.address or "").strip():
        issues.append("seller address")
    if not (invoice.seller.tax_id or "").strip():
        issues.append("seller tax number / VAT ID")
    if not (invoice.buyer.name or "").strip():
        issues.append("client name")
    if not (invoice.buyer.address or "").strip():
        issues.append("client billing address")
    if invoice.vat_rate == 0 and not (invoice.notes or "").strip():
        issues.append("VAT/tax legal reference when VAT is 0%")
    if not invoice.items:
        issues.append("at least one line item")
    elif any(not (item.description or "").strip() for item in invoice.items):
        issues.append("clear service description for every line item")
    return issues


def approve_invoice(vault: Vault, invoice_id: str) -> Invoice:
    """Assign a number and lock a draft invoice. Numbers are consumed only here."""
    invoice = next(
        (item for item in vault.data.invoices if item.id == invoice_id),
        None,
    )
    if invoice is None:
        raise ValueError("Invoice not found.")
    if invoice.status is not InvoiceStatus.DRAFT:
        raise ValueError("Only draft invoices can be approved.")
    issues = invoice_completeness_issues(invoice)
    if issues:
        raise ValueError(
            "Cannot approve an incomplete invoice. Fix Settings/Client details and "
            "regenerate the draft:\n- " + "\n- ".join(issues)
        )

    number, sequence = next_invoice_number(vault, invoice.issue_date.year)
    invoice.number = number
    invoice.status = InvoiceStatus.APPROVED
    invoice.approved_at = utcnow()
    vault.data.invoice_counters[str(invoice.issue_date.year)] = sequence
    vault.record("invoice_approved", number, invoice.id)
    vault.save()
    return invoice
