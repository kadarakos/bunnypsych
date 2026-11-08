"""Render invoices to PDF using Typst."""

from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path

from bunnypsych.models import Invoice

TYPST_TEMPLATE = r"""#set document(title: [{invoice_number}])
#set page(paper: "a4", margin: (x: 40pt, y: 50pt))
#set text(size: 10pt)
#set par(leading: 0.6em)

#let money(v) = [{currency_symbol}] + [#v]

#grid(
  columns: (1fr, 1fr),
  gutter: 20pt,
  [
    *{seller_name}* \
    {seller_address} \
    {seller_email} \
    {seller_phone}
  ],
  align(right)[
    #text(size: 14pt, weight: 700)[INVOICE] \
    Invoice \#: *{invoice_number}* \
    Issue date: {issue_date} \
    Due date: {due_date} \
    Period: {period_start} – {period_end}
  ]
)

#v(20pt)

*Bill To:* \
{buyer_name} \
{buyer_address} \
{buyer_email}

#v(20pt)

#table(
  columns: (auto, 1fr, auto, auto, auto),
  align: (left, left, right, right, right),
  stroke: 0.5pt + gray,
  fill: (x, y) => if y == 0 {{ rgb("#f7f7f7") }},
  [*Date*], [*Description*], [*Qty*], [*Unit Price*], [*Amount*],
  {items_rows}
)

#v(10pt)
#align(right)[
  #grid(
    columns: (auto, auto),
    gutter: 10pt,
    align: (left, right),
    [Subtotal:], [#money("{subtotal:.2f}")],
    [VAT ({vat_rate}%):], [#money("{vat_amount:.2f}")],
    [*Total:*], [*#money("{total:.2f}")*],
  )
]

#v(20pt)
{vat_note}

#v(10pt)
*Payment details:* \
IBAN: {iban} \
BIC: {bic}

#v(30pt)
{footer}
"""


def _find_typst() -> str | None:
    # Try common locations
    env_path = os.environ.get("TYPST_PATH")
    if env_path and Path(env_path).exists():
        return env_path
    # bundled in repo
    repo_root = Path(__file__).resolve().parents[3]
    bundled = repo_root / "typst-bin" / "typst-x86_64-pc-windows-msvc" / "typst.exe"
    if bundled.exists():
        return str(bundled)
    # in PATH
    import shutil

    found = shutil.which("typst")
    if found:
        return found
    return None


def _escape(value: str) -> str:
    """Escape text for safe insertion into Typst markup."""
    if not value:
        return ""
    # Order matters: backslash first.
    replacements = [
        ("\\", "\\\\"),
        ("#", "\\#"),
        ("[", "\\["),
        ("]", "\\]"),
        ("@", "\\@"),
        ("*", "\\*"),
        ("_", "\\_"),
        ("$", "\\$"),
        ("<", "\\<"),
        (">", "\\>"),
        ("`", "\\`"),
    ]
    for src, dst in replacements:
        value = value.replace(src, dst)
    return value


def invoice_pdf_bytes(invoice: Invoice, vault_settings) -> bytes:
    typst_bin = _find_typst()
    if typst_bin is None:
        raise RuntimeError(
            "Typst CLI not found. Install typst or set TYPST_PATH. "
            "You can download from https://github.com/typst/typst/releases"
        )

    practice = vault_settings.practice
    billing = vault_settings.billing

    # Build items rows
    items_rows = []
    for item in invoice.items:
        items_rows.append(
            f"[{_escape(item.date.isoformat())}], [{_escape(item.description)}], "
            f"[{item.quantity:g}], [#money(\"{item.unit_price:.2f}\")], [#money(\"{item.amount:.2f}\")],"
        )
    items_rows_str = "\n  ".join(items_rows)

    # Determine currency symbol
    currency_symbols = {"EUR": "€", "USD": "$", "GBP": "£", "HUF": "Ft "}
    currency_symbol = currency_symbols.get(invoice.currency, invoice.currency + " ")

    def _lines(text: str) -> str:
        # Escape each line, join with Typst hard line breaks.
        return " \\\n    ".join(_escape(line) for line in (text or "").splitlines()) or ""

    content = TYPST_TEMPLATE.format(
        invoice_number=_escape(invoice.number or "DRAFT"),
        seller_name=_escape(practice.name),
        seller_address=_lines(practice.address),
        seller_email=_escape(practice.email),
        seller_phone=_escape(practice.phone),
        buyer_name=_escape(invoice.buyer.name),
        buyer_address=_lines(invoice.buyer.address),
        buyer_email=_escape(invoice.buyer.email),
        issue_date=invoice.issue_date.isoformat(),
        due_date=invoice.due_date.isoformat(),
        period_start=invoice.period_start.isoformat(),
        period_end=invoice.period_end.isoformat(),
        items_rows=items_rows_str,
        subtotal=invoice.subtotal,
        vat_rate=invoice.vat_rate,
        vat_amount=invoice.vat_amount,
        total=invoice.total,
        vat_note=_escape(billing.tax_note) if invoice.vat_rate == 0 else "",
        iban=_escape(practice.iban),
        bic=_escape(practice.bic),
        footer=_escape(practice.invoice_footer),
        currency_symbol=currency_symbol,
    )

    with tempfile.TemporaryDirectory() as td:
        tmpdir = Path(td)
        typ_path = tmpdir / "invoice.typ"
        typ_path.write_text(content, encoding="utf-8")
        pdf_path = tmpdir / "invoice.pdf"
        result = subprocess.run(
            [typst_bin, "compile", str(typ_path), str(pdf_path)],
            cwd=str(tmpdir),
            capture_output=True,
            text=True,
            timeout=60,
        )
        if result.returncode != 0:
            raise RuntimeError(f"Typst compilation failed: {result.stderr}\n{result.stdout}")
        return pdf_path.read_bytes()
