from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from streamlit.testing.v1 import AppTest

from bunnypsych.models import (
    AppointmentStatus,
    Client,
    InvoiceItemKind,
    InvoiceStatus,
)
from bunnypsych.vault import Vault

ROOT = Path(__file__).resolve().parents[1]
APP = str(ROOT / "app.py")
PASSPHRASE = "correct horse battery staple"


def _unlocked_app(tmp_path: Path, monkeypatch) -> tuple[AppTest, Vault]:
    path = tmp_path / "ui-vault.bpv"
    monkeypatch.setenv("BUNNYPSYCH_VAULT", str(path))
    vault = Vault.create(path, PASSPHRASE)
    # Keep the Sept/Oct 2026 mock fixture inside the default date window on any run date.
    vault.settings.calendar.lookback_days = 730
    # Patterns for the mock fixture's varied title formats (single nickname placeholder).
    for layer in vault.settings.calendar.layers:
        if layer.provider == "mock":
            layer.patterns = [
                "Confirmed: (nickname)",
                "(nickname) | Zoom",
                "(nickname) (online)",
                "(nickname) - first session",
                "(nickname) (50 min)",
                "(nickname)",
            ]
    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["vault"] = vault
    at.run()
    return at, vault


def _fetch_events(at: AppTest) -> None:
    next(button for button in at.button if button.label == "Fetch events").click().run()
    assert not at.exception


def test_fresh_app_offers_vault_creation(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("BUNNYPSYCH_VAULT", str(tmp_path / "missing.bpv"))
    at = AppTest.from_file(APP, default_timeout=30).run()

    assert not at.exception
    assert any(item.value == "Create your vault" for item in at.subheader)
    assert any(item.label == "Passphrase" for item in at.text_input)


def test_settings_render_bank_and_two_rate_fields(tmp_path: Path, monkeypatch) -> None:
    at, _ = _unlocked_app(tmp_path, monkeypatch)
    at.radio[0].set_value("Settings").run()

    assert not at.exception
    assert at.title[0].value == "Settings"
    text_labels = {item.label for item in at.text_input}
    assert {"IBAN", "BIC"} <= text_labels

    at.radio(key="settings_tab").set_value("Billing").run()
    number_labels = {item.label for item in at.number_input}
    select_labels = {item.label for item in at.selectbox}
    assert {"Full rate", "Sliding scale rate"} <= number_labels
    assert "Default invoice item type" in select_labels


def test_clients_page_shows_existing_client(tmp_path: Path, monkeypatch) -> None:
    at, vault = _unlocked_app(tmp_path, monkeypatch)
    vault.add_client(
        Client(
            display_name="Kovács Anna",
            aliases=["Anna"],
            sliding_scale_rate=Decimal("35"),
            default_item_kind=InvoiceItemKind.SLIDING_SCALE,
        )
    )

    at.radio[0].set_value("Clients").run()

    assert not at.exception
    assert at.title[0].value == "Clients"
    assert any("Kovács Anna" in item.label for item in at.expander)


def test_add_client_through_the_ui(tmp_path: Path, monkeypatch) -> None:
    at, vault = _unlocked_app(tmp_path, monkeypatch)
    at.radio[0].set_value("Clients").run()

    next(item for item in at.text_input if item.label == "Display name").input("Nagy Béla")
    next(item for item in at.button if item.label == "Add client").click().run()

    assert not at.exception
    assert [client.display_name for client in vault.data.clients] == ["Nagy Béla"]
    assert at.title[0].value == "Clients"


def test_calendar_settings_renders_google_and_layer_controls(tmp_path: Path, monkeypatch) -> None:
    at, _ = _unlocked_app(tmp_path, monkeypatch)
    at.radio[0].set_value("Settings").run()
    at.radio(key="settings_tab").set_value("Calendar").run()

    assert not at.exception
    assert any(item.value == "Google account" for item in at.subheader)
    assert any(item.label == "Client ID" for item in at.text_input)
    assert any(item.label == "Redirect URI" for item in at.text_input)
    assert any(item.label == "Try a title" for item in at.text_input)
    assert any(button.label == "Connect Google account" for button in at.button)
    assert any(button.label == "Add calendar layer" for button in at.button)


def test_overview_ingests_only_checked_events(tmp_path: Path, monkeypatch) -> None:
    at, vault = _unlocked_app(tmp_path, monkeypatch)

    assert not at.exception
    assert any(button.label == "Fetch events" for button in at.button)
    assert vault.data.appointments == []

    _fetch_events(at)
    assert any(button.label == "Ingest selected" for button in at.button)
    next(button for button in at.button if button.label == "Ingest selected").click().run()

    assert not at.exception
    # No hardcoded ignore rules by default; all 19 matched events are ingested.
    assert len(vault.data.appointments) == 19
    assert all(
        appointment.status is AppointmentStatus.UNMATCHED for appointment in vault.data.appointments
    )
    assert len(vault.data.appointments) == len(
        {appointment.event_id for appointment in vault.data.appointments}
    )


def test_inbox_quick_create_links_matching_events(tmp_path: Path, monkeypatch) -> None:
    at, vault = _unlocked_app(tmp_path, monkeypatch)
    _fetch_events(at)
    next(button for button in at.button if button.label == "Ingest selected").click().run()
    at.radio[0].set_value("Inbox").run()

    assert not at.exception
    assert at.title[0].value == "Inbox"
    next(box for box in at.selectbox if box.label == "Calendar nickname").set_value("Béla").run()
    next(box for box in at.text_input if box.label == "Display name").input("Béla")
    next(
        button for button in at.button if button.label == "Create client and link events"
    ).click().run()

    assert not at.exception
    client = next(client for client in vault.data.clients if client.display_name == "Béla")
    linked = [
        appointment for appointment in vault.data.appointments if appointment.client_id == client.id
    ]
    assert len(linked) == 4
    assert all(appointment.status is AppointmentStatus.MATCHED for appointment in linked)
    assert all(appointment.link_source.value == "manual" for appointment in linked)


def test_full_invoice_workflow_through_the_ui(tmp_path: Path, monkeypatch) -> None:
    at, vault = _unlocked_app(tmp_path, monkeypatch)
    vault.settings.practice.name = "BunnyPsych Practice"
    vault.settings.practice.address = "Practice Street 1\n10115 Berlin"
    vault.settings.practice.tax_id = "12/345/67890"
    vault.settings.billing.tax_note = "Gemäß § 19 UStG wird keine Umsatzsteuer berechnet."
    vault.add_client(Client(display_name="Béla", billing_address="Béla Weg 2\n20095 Hamburg"))
    vault.save()
    at.run()

    _fetch_events(at)
    next(button for button in at.button if button.label == "Ingest selected").click().run()
    at.radio[0].set_value("Invoices").run()

    assert not at.exception
    assert at.title[0].value == "Invoices"
    next(button for button in at.button if button.label == "Generate draft invoices").click().run()

    assert not at.exception
    assert len(vault.data.invoices) == 1
    invoice = vault.data.invoices[0]
    assert invoice.status is InvoiceStatus.DRAFT
    assert len(invoice.items) == 4

    next(button for button in at.button if button.label == "Approve invoice").click().run()

    assert not at.exception
    assert invoice.status is InvoiceStatus.APPROVED
    assert invoice.number == "2026-0001"
