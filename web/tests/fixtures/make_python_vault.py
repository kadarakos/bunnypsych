"""Write python-vault.bpv with the Python app's own code. Run from the repository root:

uv run python web/tests/fixtures/make_python_vault.py
"""

from datetime import date
from decimal import Decimal
from pathlib import Path

from bunnypsych.calendar_sync import events_to_appointments
from bunnypsych.ingestion import ingest_appointments
from bunnypsych.invoicing import approve_invoice, generate_draft_invoices
from bunnypsych.models import Client, GoogleAccount
from bunnypsych.providers.mock import MockProvider
from bunnypsych.vault import Vault

target = Path(__file__).with_name("python-vault.bpv")
target.unlink(missing_ok=True)
vault = Vault.create(target, "python fixture passphrase")
vault.settings.practice.address = "Example Street 1\n10115 Berlin"
vault.settings.practice.tax_id = "12/345/67890"
vault.settings.billing.vat_rate = Decimal("19")
vault.settings.calendar.google_client_secret = "fake-client-secret"
vault.settings.calendar.google_account = GoogleAccount(access_token="fake-access-token")
vault.add_client(Client(display_name="Eszter", billing_address="Example Road 2", full_rate=Decimal("72.5")))

layer = vault.settings.calendar.layers[0]
events = MockProvider().fetch_events(layer.calendar_id, date(2026, 9, 1), date(2026, 10, 31))
ingest_appointments(vault, events_to_appointments(events, layer, vault.settings.calendar).appointments)
[invoice] = generate_draft_invoices(vault, date(2026, 9, 1), date(2026, 9, 30), issue_date=date(2026, 10, 1))
approve_invoice(vault, invoice.id)
target.with_name(target.name + ".bak").unlink()
print(invoice.number, invoice.subtotal, invoice.vat_amount, invoice.total, len(vault.data.appointments))
