"""Parse intake form PDFs into client data.

The intake form is a one-page template with labelled blank lines, for example::

    Full Name: _________________________  Date of Birth: _____________________
    Address: __________________________________________________________________
    Email: ______________________________ Phone: _____________________

Clients fill the PDF in digitally (or it is printed and re-scanned), so the parser
works on extracted text and tolerates both "value then underscore" and
"underscore replaced by value" layouts.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader


@dataclass
class IntakeData:
    full_name: str = ""
    date_of_birth: str = ""
    address: str = ""
    email: str = ""
    phone: str = ""
    name_you_go_by: str = ""
    gender_identity: str = ""
    emergency_contact: str = ""

    @property
    def has_any_value(self) -> bool:
        return any(
            value
            for value in (
                self.full_name,
                self.date_of_birth,
                self.address,
                self.email,
                self.phone,
                self.name_you_go_by,
                self.gender_identity,
                self.emergency_contact,
            )
        )


_LABELS = (
    "Full Name",
    "Date of Birth",
    "Address",
    "Email",
    "Phone",
    "Name you go by",
    "Gender identity",
    "Emergency Contact",
)

# Stop capture at the next known label on the same line, or at end of line.
_STOP = r"(?=\s+(?:" + "|".join(_LABELS) + r"):|\s*$|\n)"

_FIELD_PATTERNS = {
    "full_name": re.compile(rf"Full Name:\s*(.*?){_STOP}", re.IGNORECASE),
    "date_of_birth": re.compile(rf"Date of Birth:\s*(.*?){_STOP}", re.IGNORECASE),
    "address": re.compile(rf"Address:\s*(.*?){_STOP}", re.IGNORECASE),
    "email": re.compile(rf"Email:\s*(.*?){_STOP}", re.IGNORECASE),
    "phone": re.compile(rf"Phone:\s*(.*?){_STOP}", re.IGNORECASE),
    "name_you_go_by": re.compile(rf"Name you go by:\s*(.*?){_STOP}", re.IGNORECASE),
    "gender_identity": re.compile(rf"Gender identity:\s*(.*?){_STOP}", re.IGNORECASE),
    # The emergency contact value sits on the line after the label.
    "emergency_contact": re.compile(
        r"Emergency Contact:[^\n]*\n\s*([^\n]+?)\s*(?:\n|$)",
        re.IGNORECASE,
    ),
}


def _clean(value: str) -> str:
    """Strip blank-line filler and collapse whitespace."""
    if not value:
        return ""
    value = value.replace("\r", " ")
    value = re.sub(r"[_—–-]{2,}", " ", value)
    value = re.sub(r"\s+", " ", value)
    return value.strip(" :-")


def parse_intake_text(text: str) -> IntakeData:
    """Extract client fields from the raw text of an intake form."""
    # The page header carries the therapist's own contact details; only parse the
    # client-facing section that follows it.
    marker = re.search(r"Personal Data", text, re.IGNORECASE)
    if marker:
        text = text[marker.start() :]
    data = IntakeData()
    for field, pattern in _FIELD_PATTERNS.items():
        match = pattern.search(text)
        if match:
            setattr(data, field, _clean(match.group(1)))
    return data


def parse_intake_pdf(path: Path | str) -> IntakeData:
    """Read an intake form PDF and extract the client fields."""
    reader = PdfReader(str(path))
    pages: list[str] = []
    for page in reader.pages:
        try:
            pages.append(page.extract_text())
        except Exception:  # noqa: BLE001 - a broken page should not hide the rest
            continue
    return parse_intake_text("\n".join(pages))


def intake_to_client_data(intake: IntakeData) -> dict[str, str]:
    """Map parsed intake fields onto ``Client`` field names."""
    display_name = intake.name_you_go_by or intake.full_name
    notes_parts: list[str] = []
    if intake.date_of_birth:
        notes_parts.append(f"Date of birth: {intake.date_of_birth}")
    if intake.gender_identity:
        notes_parts.append(f"Gender identity: {intake.gender_identity}")
    if intake.emergency_contact:
        notes_parts.append(f"Emergency contact: {intake.emergency_contact}")
    return {
        "display_name": display_name,
        "invoice_name": intake.full_name or display_name,
        "email": intake.email,
        "billing_address": intake.address,
        "notes": "\n".join(notes_parts),
    }
