"""Extract a client nickname from a calendar event title.

Titles created by practice-management tools tend to add qualifiers such as
"Confirmed:", "(online)", "| Zoom" or "first session". The parser removes
known noise, but never guesses which real person is behind a nickname.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence

from bunnypsych.rules import DEFAULT_NICKNAME_NOISE

_PREFIX_RE = re.compile(
    r"^(?:confirmed|appointment|booking|session|termin|foglalás)\s*[:\-–—]\s*",
    re.IGNORECASE,
)
_DURATION_RE = re.compile(
    r"\s*[\(\[\{]\s*\d+\s*(?:min|mins|minutes|perc)\s*[\)\]\}]\s*$",
    re.IGNORECASE,
)
_WHITESPACE_RE = re.compile(r"\s+")
_EDGE_PUNCTUATION = " \t\r\n.,;:!?()[]{}<>\"'`-–—|/\\"


def _strip_noise(text: str, token: str) -> str:
    escaped = re.escape(token)
    patterns = (
        rf"\s*[\(\[\{{]\s*{escaped}\s*[\)\]\}}]\s*$",
        rf"\s*[-–—|/,]\s*{escaped}\s*$",
        rf"\s+{escaped}\s*$",
    )
    for pattern in patterns:
        text = re.sub(pattern, "", text, flags=re.IGNORECASE)
    return text


def parse_nickname(
    title: str,
    noise_tokens: Sequence[str] | None = None,
) -> str:
    """Return the cleaned nickname from a calendar title.

    If the title consists only of noise, the cleaned original title is returned
    so the appointment still has a stable, human-readable label.
    """
    original = _WHITESPACE_RE.sub(" ", unicodedata.normalize("NFKC", title or "")).strip()
    text = _PREFIX_RE.sub("", original)
    text = _DURATION_RE.sub("", text)

    tokens = DEFAULT_NICKNAME_NOISE if noise_tokens is None else noise_tokens
    for token in sorted(
        {token.strip() for token in tokens if token.strip()}, key=len, reverse=True
    ):
        text = _strip_noise(text, token)

    text = _WHITESPACE_RE.sub(" ", text).strip().strip(_EDGE_PUNCTUATION)
    return text or original
