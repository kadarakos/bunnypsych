"""Run the app with a temporary demo vault for end-to-end verification."""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEMO_VAULT = ROOT / "data" / "demo_vault.bpv"
os.environ["BUNNYPSYCH_VAULT"] = str(DEMO_VAULT)

sys.path.insert(0, str(ROOT / "src"))

from bunnypsych.models import BillingSettings, Client, InvoiceItemKind  # noqa: E402
from bunnypsych.vault import Vault  # noqa: E402

PASSPHRASE = "demo passphrase for verification"


MOCK_PATTERNS = [
    "Confirmed: (nickname)",
    "(nickname) | Zoom",
    "(nickname) (online)",
    "(nickname) - first session",
    "(nickname) (50 min)",
    "(nickname)",
]


def seed() -> Vault:
    if DEMO_VAULT.exists():
        vault = Vault.unlock(DEMO_VAULT, PASSPHRASE)
    else:
        vault = Vault.create(DEMO_VAULT, PASSPHRASE)
        vault.settings.practice.name = "Dr. Demo Practice"
        vault.settings.practice.iban = "HU00117730161111101800000000"
        vault.settings.practice.bic = "OTPVHUHB"
        vault.settings.practice.email = "practice@example.test"
        vault.settings.billing = BillingSettings(
            full_rate=60,
            sliding_scale_rate=40,
            default_item_kind=InvoiceItemKind.FULL,
            invoice_prefix="DEMO-",
            invoice_number_format="{year}-{seq:04d}",
        )
        vault.add_client(Client(display_name="Nagy Béla", email="bela@example.test"))
        vault.add_client(Client(display_name="Eszter", email="eszter@example.test"))
        vault.add_client(
            Client(
                display_name="Kovács Anna",
                aliases=["Anna"],
                email="kovacs.anna@example.test",
                default_item_kind=InvoiceItemKind.SLIDING_SCALE,
            )
        )
        vault.add_client(
            Client(display_name="Nagy Anna", aliases=["Anna"], email="nagy.anna@example.test")
        )
        vault.add_client(Client(display_name="Dávid", email="david@example.test"))
        vault.add_client(Client(display_name="Réka", email="reka@example.test"))

    # Keep demo usable with current pattern model (no smart parsing/hardcoded ignores).
    changed = False
    if vault.settings.calendar.ignore_titles != "^Block$":
        vault.settings.calendar.ignore_titles = "^Block$"
        changed = True
    for layer in vault.settings.calendar.layers:
        if layer.provider == "mock" and layer.patterns != MOCK_PATTERNS:
            layer.patterns = list(MOCK_PATTERNS)
            changed = True
    if changed or not DEMO_VAULT.exists():
        vault.save()
    return vault


if __name__ == "__main__":
    seed()
    import streamlit.web.cli as stcli

    sys.argv = [
        "streamlit",
        "run",
        str(ROOT / "app.py"),
        "--server.port",
        "8502",
        "--server.headless",
        "true",
    ]
    sys.exit(stcli.main())
