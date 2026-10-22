from __future__ import annotations

import pytest

from bunnypsych.names import normalize_name
from bunnypsych.nickname import parse_nickname


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("  Anna   Kovács ", "anna kovács"),
        ("KOVÁCS Anna", "kovács anna"),
        ("Ａｎｎａ", "anna"),
        ("(Anna)", "anna"),
        ("O'Brien", "o'brien"),
        ("", ""),
    ],
)
def test_normalize_name(raw: str, expected: str) -> None:
    assert normalize_name(raw) == expected


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("Confirmed: Béla", "Béla"),
        ("Appointment: Béla", "Béla"),
        ("Béla (online)", "Béla"),
        ("Eszter | Zoom", "Eszter"),
        ("Eszter - first session", "Eszter"),
        ("Dávid (50 min)", "Dávid"),
        ("Réka (online)", "Réka"),
        ("Anna | Zoom", "Anna"),
        ("Kovács Anna", "Kovács Anna"),
        ("  Anna   Kovács  ", "Anna Kovács"),
        ("Anna - online session", "Anna"),
        ("Session: Anna", "Anna"),
        ("Block", "Block"),
    ],
)
def test_parse_nickname(title: str, expected: str) -> None:
    assert parse_nickname(title) == expected


def test_parse_nickname_with_custom_noise() -> None:
    assert parse_nickname("Anna - intro call", ["intro call"]) == "Anna"


def test_parse_nickname_keeps_noise_only_title_as_fallback() -> None:
    assert parse_nickname("(online)") == "(online)"
