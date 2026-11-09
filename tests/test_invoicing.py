from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

import pytest

from bunnypsych.invoicing import (
    approve_invoice,
    generate_draft_invoices,
    next_invoice_number,
    unbilled_appointments,
)
from bunnypsych.models import (
    Appointment,
    AppointmentStatus,
    BillingSettings,
    Client,
    Invoice,
    InvoiceItemKind,
    InvoiceStatus,
    PersonSnapshot,
)
from bunnypsych.vault import Vault

PASSPHRASE = "correct horse battery staple"


def make_vault(tmp_path: Path) -> Vault:
    return Vault.create(tmp_path / "vault.bpv", PASSPHRASE)


def make_appointment(
    event_id: str,
    client_id: str | None,
    *,
    day: int = 2,
    status: AppointmentStatus = AppointmentStatus.MATCHED,
    **overrides,
) -> Appointment:
    return Appointment(
        event_id=event_id,
        nickname="Anna",
        start=datetime(2026, 9, day, 9, tzinfo=UTC),
        status=status,
        client_id=client_id,
        **overrides,
    )


def configure_billing(vault: Vault) -> None:
    vault.settings.practice.name = "BunnyPsych Practice"
    vault.settings.practice.address = "Practice Street 1\n10115 Berlin"
    vault.settings.practice.tax_id = "12/345/67890"
    vault.settings.billing = BillingSettings(
        full_rate=Decimal("100"),
        sliding_scale_rate=Decimal("40"),
        payment_terms_mode="end_of_month_plus_grace",
        grace_days=7,
        service_label="Psychotherapy session",
        invoice_prefix="BP-",
        invoice_number_format="{year}-{seq:04d}",
        tax_note="Gemäß § 19 UStG wird keine Umsatzsteuer berechnet.",
    )
    vault.save()


def make_invoice_ready_data(vault: Vault) -> tuple[Client, Client]:
    anna = vault.add_client(
        Client(
            display_name="Kovács Anna",
            billing_address="Anna Straße 1\n10115 Berlin",
            full_rate=Decimal("90"),
            default_item_kind=InvoiceItemKind.FULL,
        )
    )
    bela = vault.add_client(
        Client(
            display_name="Béla",
            billing_address="Béla Weg 2\n20095 Hamburg",
            sliding_scale_rate=Decimal("30"),
            default_item_kind=InvoiceItemKind.SLIDING_SCALE,
        )
    )
    vault.data.appointments.extend(
        [
            make_appointment("anna-1", anna.id, day=2),
            make_appointment("anna-2", anna.id, day=9),
            make_appointment("bela-1", bela.id, day=3),
        ]
    )
    return anna, bela


def test_generate_one_draft_per_client_with_item_kind_and_rate(tmp_path: Path) -> None:
    vault = make_vault(tmp_path)
    configure_billing(vault)
    anna, bela = make_invoice_ready_data(vault)
    outside = make_appointment("outside", anna.id, day=1)
    outside.start = datetime(2026, 8, 31, 9, tzinfo=UTC)
    unmatched = make_appointment("unknown", None, status=AppointmentStatus.UNMATCHED)
    invoiced = make_appointment("old", bela.id, day=4, invoice_id="inv_old")
    vault.data.appointments.extend([outside, unmatched, invoiced])

    created = generate_draft_invoices(
        vault,
        date(2026, 9, 1),
        date(2026, 9, 30),
        issue_date=date(2026, 10, 1),
    )

    assert len(created) == 2
    by_client = {invoice.client_id: invoice for invoice in created}
    anna_invoice = by_client[anna.id]
    bela_invoice = by_client[bela.id]

    assert anna_invoice.status is InvoiceStatus.DRAFT
    assert anna_invoice.number is None
    assert anna_invoice.buyer.name == "Kovács Anna"
    assert anna_invoice.seller.name == "BunnyPsych Practice"
    assert anna_invoice.issue_date == date(2026, 10, 1)
    assert anna_invoice.due_date == date(2026, 11, 7)
    assert [item.kind for item in anna_invoice.items] == [
        InvoiceItemKind.FULL,
        InvoiceItemKind.FULL,
    ]
    assert [item.unit_price for item in anna_invoice.items] == [
        Decimal("90.00"),
        Decimal("90.00"),
    ]
    assert [item.date for item in anna_invoice.items] == [
        date(2026, 9, 2),
        date(2026, 9, 9),
    ]
    assert anna_invoice.total == Decimal("180.00")

    assert [item.kind for item in bela_invoice.items] == [InvoiceItemKind.SLIDING_SCALE]
    assert bela_invoice.items[0].unit_price == Decimal("30.00")
    assert bela_invoice.total == Decimal("30.00")

    assert [item.invoice_id for item in vault.data.appointments[:3]] == [
        anna_invoice.id,
        anna_invoice.id,
        bela_invoice.id,
    ]
    assert outside.invoice_id is None
    assert unmatched.invoice_id is None
    assert invoiced.invoice_id == "inv_old"

    reloaded = Vault.unlock(tmp_path / "vault.bpv", PASSPHRASE)
    assert len(reloaded.data.invoices) == 2
    assert reloaded.data.appointments[0].invoice_id == anna_invoice.id


def test_generating_again_does_not_duplicate_invoices(tmp_path: Path) -> None:
    vault = make_vault(tmp_path)
    configure_billing(vault)
    make_invoice_ready_data(vault)
    generate_draft_invoices(vault, date(2026, 9, 1), date(2026, 9, 30))

    created = generate_draft_invoices(vault, date(2026, 9, 1), date(2026, 9, 30))

    assert created == []
    assert len(vault.data.invoices) == 2


def test_approval_assigns_sequential_numbers_only_once(tmp_path: Path) -> None:
    vault = make_vault(tmp_path)
    configure_billing(vault)
    make_invoice_ready_data(vault)
    created = generate_draft_invoices(vault, date(2026, 9, 1), date(2026, 9, 30))
    first, second = created

    assert next_invoice_number(vault, 2026) == ("BP-2026-0001", 1)
    assert next_invoice_number(vault, 2026) == ("BP-2026-0001", 1)

    approved = approve_invoice(vault, first.id)

    assert approved.number == "BP-2026-0001"
    assert approved.status is InvoiceStatus.APPROVED
    assert approved.approved_at is not None
    assert vault.data.invoice_counters == {"2026": 1}

    approved_second = approve_invoice(vault, second.id)

    assert approved_second.number == "BP-2026-0002"
    assert vault.data.invoice_counters == {"2026": 2}

    with pytest.raises(ValueError, match="Only draft invoices"):
        approve_invoice(vault, first.id)


def test_approval_requires_line_items(tmp_path: Path) -> None:
    vault = make_vault(tmp_path)
    invoice = Invoice(
        client_id="cli_1",
        seller=PersonSnapshot(
            name="Practice", address="Practice St 1", tax_id="12/345/67890"
        ),
        buyer=PersonSnapshot(name="Anna", address="Anna St 1"),
        period_start=date(2026, 9, 1),
        period_end=date(2026, 9, 30),
        issue_date=date(2026, 10, 1),
        due_date=date(2026, 10, 9),
        notes="§ 19 UStG",
    )
    vault.data.invoices.append(invoice)

    with pytest.raises(ValueError, match="line item"):
        approve_invoice(vault, invoice.id)


def test_generation_rejects_reversed_period(tmp_path: Path) -> None:
    vault = make_vault(tmp_path)

    with pytest.raises(ValueError, match="must not be before"):
        generate_draft_invoices(vault, date(2026, 9, 30), date(2026, 9, 1))


def test_unbilled_excludes_archived_clients_and_non_billable_rows(tmp_path: Path) -> None:
    vault = make_vault(tmp_path)
    active = vault.add_client(Client(display_name="Active"))
    archived = vault.add_client(Client(display_name="Archived", archived=True))
    billable = make_appointment("billable", active.id)
    not_billable = make_appointment("not-billable", active.id, day=3, billable=False)
    archived_row = make_appointment("archived", archived.id, day=4)
    vault.data.appointments.extend([billable, not_billable, archived_row])

    assert unbilled_appointments(vault) == [billable]
