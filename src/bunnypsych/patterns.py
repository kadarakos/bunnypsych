"""User-editable title patterns: verbatim text + a single client placeholder.

Patterns find billable appointments in calendar titles and extract the client
identity (nickname) used to link to the Client database.  Use exactly one
placeholder — ``(nickname)``, ``(client)``, or ``(name)`` — for the part that
identifies the client; everything else is literal text.  No other data is
auto-filled from titles.

Examples::

    Session with (nickname).
    (client) - therapy
    [therapy] (nickname)

Patterns are matched case-insensitively against whitespace-normalised titles.
Literal regex metacharacters in the template are escaped, so a template can
never become an arbitrary regular expression.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache

# Accepted placeholder names for the client identity (exactly one per pattern).
IDENTITY_FIELDS = ("nickname", "name", "client")
_PLACEHOLDER_RE = re.compile(r"\((" + "|".join(IDENTITY_FIELDS) + r")\)")
_WHITESPACE_RE = re.compile(r"\s+")
_EDGE_PUNCTUATION = " \t\r\n.,;:!?()[]{}<>\"'`-–—|/\\"


class TemplateError(ValueError):
    """Raised when a title template is not valid."""


def normalize_title(text: str) -> str:
    """Normalise a title the same way templates are normalised."""
    return _WHITESPACE_RE.sub(" ", unicodedata.normalize("NFKC", text or "")).strip()


def normalize_name(value: str) -> str:
    """Return a stable comparison key for a nickname or client name.

    Unicode is normalized, case is folded, whitespace is collapsed, and
    surrounding punctuation is removed. Internal punctuation is preserved so
    that different people are not accidentally merged.
    """
    text = unicodedata.normalize("NFKC", value or "").casefold()
    text = re.sub(r"\s+", " ", text).strip()
    return text.strip(_EDGE_PUNCTUATION)


def _collapse_whitespace(text: str) -> str:
    """Collapse whitespace but keep leading/trailing spaces (they are meaningful)."""
    return _WHITESPACE_RE.sub(" ", unicodedata.normalize("NFKC", text or ""))


@dataclass(frozen=True)
class ParsedTemplate:
    """A validated title template and its compiled matcher."""

    template: str
    regex: re.Pattern[str]
    fields: tuple[str, ...]

    def match(self, title: str) -> dict[str, str] | None:
        """Return the named fields when ``title`` matches, else ``None``."""
        found = self.regex.fullmatch(normalize_title(title))
        if found is None:
            return None
        return {name: value for name, value in found.groupdict().items() if value is not None}


def extract_identity(fields: dict[str, str]) -> str:
    """Return the client identity (nickname) from captured fields."""
    for key in IDENTITY_FIELDS:
        value = fields.get(key)
        if value and value.strip():
            return value.strip()
    for value in fields.values():
        if value and value.strip():
            return value.strip()
    return ""


def _literal_to_regex(literal: str) -> str:
    """Escape literal text, but let any run of spaces match any whitespace."""
    escaped = re.escape(_collapse_whitespace(literal))
    return escaped.replace(r"\ ", r"\s+")


@lru_cache(maxsize=256)
def parse_template(template: str) -> ParsedTemplate:
    """Compile a template, raising :class:`TemplateError` with a readable reason."""
    cleaned = normalize_title(template)
    if not cleaned:
        raise TemplateError("A pattern cannot be empty.")

    parts = _PLACEHOLDER_RE.split(cleaned)
    # split() returns [literal, field, literal, field, ..., literal]
    literal_parts = parts[0::2]
    field_parts = parts[1::2]

    if not field_parts:
        raise TemplateError(
            "A pattern must contain exactly one placeholder, for example (nickname)."
        )
    if len(field_parts) > 1:
        names = ", ".join(f"({name})" for name in field_parts)
        raise TemplateError(
            f"A pattern can contain only one placeholder ({names} found). "
            "Use (nickname) for the client identity; everything else must be literal text."
        )
    name = field_parts[0]
    if name not in IDENTITY_FIELDS:
        allowed = ", ".join(f"({n})" for n in IDENTITY_FIELDS)
        raise TemplateError(
            f"Unknown placeholder ({name}). Use {allowed} for the client identity."
        )

    pieces: list[str] = []
    for index, literal in enumerate(literal_parts):
        pieces.append(_literal_to_regex(literal))
        if index < len(field_parts):
            pieces.append(rf"(?P<{name}>.+?)")

    pattern = "".join(pieces)
    try:
        compiled = re.compile(pattern, re.IGNORECASE)
    except re.error as exc:  # pragma: no cover - guarded by construction
        raise TemplateError(f"Could not compile the pattern: {exc}") from exc
    return ParsedTemplate(template=cleaned, regex=compiled, fields=tuple(field_parts))


def match_title(template: str, title: str) -> dict[str, str] | None:
    """Convenience wrapper for a single template."""
    return parse_template(template).match(title)


def match_any(
    templates: list[str] | tuple[str, ...], title: str
) -> tuple[str, dict[str, str]] | None:
    """Return the first matching template and its fields, if any."""
    cleaned = [t.strip() for t in templates if t and t.strip()]
    if not cleaned:
        # No patterns means match everything and use the whole title as nickname
        return ("(nickname)", {"nickname": title or ""})
    for template in cleaned:
        fields = parse_template(template).match(title)
        if fields is not None:
            return template, fields
    return None
