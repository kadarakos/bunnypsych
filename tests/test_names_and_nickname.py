from __future__ import annotations

import pytest

from bunnypsych.patterns import normalize_name, normalize_title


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
        ("  Anna   Kovács  ", "Anna Kovács"),
        ("Kovács Anna", "Kovács Anna"),
        ("Session with Anna.", "Session with Anna."),
        ("", ""),
    ],
)
def test_normalize_title(title: str, expected: str) -> None:
    assert normalize_title(title) == expected
