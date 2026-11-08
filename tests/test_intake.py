from pathlib import Path

from bunnypsych.intake import intake_to_client_data, parse_intake_pdf, parse_intake_text

FILLED = """Intake Form

Erika Example, MSc. Psychologist
Phone: +49 30 0000000
E-mail: therapist@example.com

Personal Data
Full Name: Anna Schmidt  Date of Birth: 1990-04-12
Address: Okerstrasse 12, 12049 Berlin
Email: anna.schmidt@example.com Phone: +49 170 1234567
Optional
Name you go by: Anna
Gender identity: female
Emergency Contact: Name (relation) and phone number
Max Schmidt (brother) +49 170 7654321

Treatment & Financial Agreement
"""

BLANK = """Intake Form

Erika Example, MSc. Psychologist
Phone: +49 30 0000000

Personal Data
Full Name: _________________________  Date of Birth: _____________________
Address: _____________________________________________________________________________
Email: ______________________________ Phone: _____________________
Optional
Name you go by: _______________________________________________
Gender identity: ________________________________________________
Emergency Contact: Name (relation) and phone number
_________________________________________________________________________
"""


def test_parse_filled_intake_text() -> None:
    data = parse_intake_text(FILLED)
    assert data.full_name == "Anna Schmidt"
    assert data.date_of_birth == "1990-04-12"
    assert data.address == "Okerstrasse 12, 12049 Berlin"
    assert data.email == "anna.schmidt@example.com"
    assert data.phone == "+49 170 1234567"
    assert data.name_you_go_by == "Anna"
    assert data.gender_identity == "female"
    assert data.emergency_contact == "Max Schmidt (brother) +49 170 7654321"
    assert data.has_any_value


def test_blank_form_yields_empty_fields_and_ignores_therapist_header() -> None:
    data = parse_intake_text(BLANK)
    assert not data.has_any_value
    assert data.phone == ""
    assert data.email == ""


def test_client_mapping_prefers_preferred_name() -> None:
    mapping = intake_to_client_data(parse_intake_text(FILLED))
    assert mapping["display_name"] == "Anna"
    assert mapping["invoice_name"] == "Anna Schmidt"
    assert mapping["email"] == "anna.schmidt@example.com"
    assert mapping["billing_address"] == "Okerstrasse 12, 12049 Berlin"
    assert "Date of birth: 1990-04-12" in mapping["notes"]
    assert "Emergency contact: Max Schmidt (brother)" in mapping["notes"]


def test_parse_blank_pdf_fixture() -> None:
    pdf = Path(__file__).resolve().parents[1] / "data" / "Intake-Form.pdf"
    data = parse_intake_pdf(pdf)
    assert not data.has_any_value
