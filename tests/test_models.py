from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

import pytest
from pydantic import ValidationError

from bunnypsych.models import (
    Appointment,
    AppointmentStatus,
    BillingSettings,
    Client,
    Invoice,
    InvoiceItem,
    InvoiceItemKind,
    LinkSource,
    PersonSnapshot,
    PracticeSettings,
    VaultData,
)


def aware(hour: int = 9) -> datetime:
    return datetime(2026, 9, 1, hour, 0, tzinfo=UTC)


def make_invoice(**overrides: Any) -> Invoice:
    data: dict[str, Any] = {
        "client_id": "cli_1",
        "seller": PersonSnapshot(name="BunnyPsych Practice"),
        "buyer": PersonSnapshot(name="Kovács Anna"),
        "period_start": date(2026, 9, 1),
        "period_end": date(2026, 9, 30),
        "issue_date": date(2026, 10, 1),
        "due_date": date(2026, 10, 9),
        "vat_rate": Decimal("27"),
        "items": [
            InvoiceItem(date=date(2026, 9, 2), description="Session", unit_price=Decimal("60")),
            InvoiceItem(date=date(2026, 9, 9), description="Session", unit_price=Decimal("60")),
        ],
    }
    data.update(overrides)
    return Invoice(**data)


def test_client_defaults_and_alias_cleanup() -> None:
    client = Client(
        display_name="Kovács Anna",
        aliases=[" Anna ", "anna", "Kovács Anna", "", "Anni"],
    )

    assert client.invoice_name == "Kovács Anna"
    assert client.aliases == ["Anna", "Anni"]


def test_client_rejects_invalid_email() -> None:
    with pytest.raises(ValidationError):
        Client(display_name="Anna", email="not-an-email")


def test_invoice_item_kinds_are_full_and_sliding_scale() -> None:
    assert [kind.value for kind in InvoiceItemKind] == ["full", "sliding_scale"]
    assert InvoiceItemKind.FULL.label == "Full"
    assert InvoiceItemKind.SLIDING_SCALE.label == "Sliding scale"


def test_billing_defaults_include_both_rates() -> None:
    billing = BillingSettings()

    assert billing.full_rate == Decimal("60.00")
    assert billing.sliding_scale_rate == Decimal("40.00")
    assert billing.default_item_kind is InvoiceItemKind.FULL


def test_client_rate_overrides_fall_back_to_practice_defaults() -> None:
    billing = BillingSettings(full_rate=Decimal("100"), sliding_scale_rate=Decimal("50"))
    client = Client(display_name="Anna")

    assert client.rate_for(InvoiceItemKind.FULL, billing) == Decimal("100.00")
    assert client.rate_for(InvoiceItemKind.SLIDING_SCALE, billing) == Decimal("50.00")

    overridden = Client(
        display_name="Béla",
        full_rate=Decimal("90"),
        sliding_scale_rate=Decimal("30"),
    )

    assert overridden.rate_for(InvoiceItemKind.FULL, billing) == Decimal("90.00")
    assert overridden.rate_for(InvoiceItemKind.SLIDING_SCALE, billing) == Decimal("30.00")


def test_practice_bank_details_are_normalised() -> None:
    practice = PracticeSettings(
        iban="gb82 west 1234 5698 7654 32",
        bic="west gb 2l",
    )

    assert practice.iban == "GB82WEST12345698765432"
    assert practice.bic == "WESTGB2L"


def test_practice_rejects_invalid_iban() -> None:
    with pytest.raises(ValidationError):
        PracticeSettings(iban="GBXXWEST12345698765432")


def test_practice_accepts_format_valid_iban_with_fake_check_digits() -> None:
    practice = PracticeSettings(iban="hu00 1177 3016 1111 1018 0000 0000")

    assert practice.iban == "HU00117730161111101800000000"


def test_practice_rejects_invalid_bic() -> None:
    with pytest.raises(ValidationError):
        PracticeSettings(bic="12345678")


def test_appointment_requires_aware_start() -> None:
    with pytest.raises(ValidationError):
        Appointment(event_id="evt-1", nickname="Anna", start=datetime(2026, 9, 1, 9, 0))


def test_appointment_end_must_be_after_start() -> None:
    with pytest.raises(ValidationError):
        Appointment(
            event_id="evt-1",
            nickname="Anna",
            start=aware(10),
            end=aware(9),
        )


def test_matched_appointment_requires_client() -> None:
    with pytest.raises(ValidationError):
        Appointment(
            event_id="evt-1",
            nickname="Anna",
            start=aware(),
            status=AppointmentStatus.MATCHED,
        )


def test_ignored_appointment_has_no_client() -> None:
    appointment = Appointment(
        event_id="evt-1",
        nickname="Block",
        start=aware(),
        status=AppointmentStatus.IGNORED,
        link_source=LinkSource.IGNORED,
    )

    assert appointment.client_id is None
    assert appointment.duration_minutes is None


def test_invoice_totals_are_recomputed() -> None:
    invoice = make_invoice()

    assert invoice.subtotal == Decimal("120.00")
    assert invoice.vat_amount == Decimal("32.40")
    assert invoice.total == Decimal("152.40")


def test_invoice_rejects_due_before_issue() -> None:
    with pytest.raises(ValidationError):
        make_invoice(due_date=date(2026, 9, 30))


def test_vault_roundtrip_preserves_decimal_and_links() -> None:
    vault = VaultData()
    vault.clients.append(Client(display_name="Kovács Anna", aliases=["Anna"]))
    vault.invoices.append(make_invoice())

    restored = VaultData.model_validate_json(vault.model_dump_json())

    assert restored == vault
    assert restored.invoices[0].total == Decimal("152.40")
