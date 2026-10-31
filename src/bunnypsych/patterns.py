"""Strict, user-editable title patterns.

Users describe titles with a tiny template language instead of a regular
expression.  The only placeholder is ``(nickname)``; everything else is
literal text.  This keeps the feature approachable while still allowing the
practice to decide which calendar events are billable.

Examples::

    Session with (nickname).
    (nickname) - therapy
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

ALLOWED_FIELDS = frozenset({"nickname"})
_PLACEHOLDER_RE = re.compile(r"\(([A-Za-z_][A-Za-z0-9_]*)\)")
_WHITESPACE_RE = re.compile(r"\s+")


class TemplateError(ValueError):
    """Raised when a title template is not valid."""


def normalize_title(text: str) -> str:
    """Normalise a title the same way templates are normalised."""
    return _WHITESPACE_RE.sub(" ", unicodedata.normalize("NFKC", text or "")).strip()


def _collapse_whitespace(text: str) -> str:
    """Collapse whitespace but keep leading/trailing spaces (they are meaningful)."""
    return _WHITESPACE_RE.sub(" ", unicodedata.normalize("NFKC", text or ""))


@dataclass(frozen=True)
class ParsedTemplate:
    """A validated title template and its compiled matcher."""

    template: str
    regex: re.Pattern[str]

    def match(self, title: str) -> dict[str, str] | None:
        """Return the named fields when ``title`` matches, else ``None``."""
        found = self.regex.fullmatch(normalize_title(title))
        if found is None:
            return None
        return {name: value for name, value in found.groupdict().items() if value is not None}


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

    unknown = sorted({name for name in field_parts if name not in ALLOWED_FIELDS})
    if unknown:
        allowed = ", ".join(f"({name})" for name in sorted(ALLOWED_FIELDS))
        raise TemplateError(
            f"Unknown field {', '.join(f'({name})' for name in unknown)}. "
            f"Use only {allowed}. Everything else is literal text."
        )
    nickname_count = sum(1 for name in field_parts if name == "nickname")
    if nickname_count == 0:
        raise TemplateError("The pattern must contain (nickname) so the client can be identified.")
    if nickname_count > 1:
        raise TemplateError("(nickname) can only appear once.")
    if cleaned != "(nickname)" and not any(part.strip() for part in literal_parts):
        raise TemplateError("Add some literal text around (nickname), for example 'Session with '.")

    pieces: list[str] = []
    for index, literal in enumerate(literal_parts):
        pieces.append(_literal_to_regex(literal))
        if index < len(field_parts) and field_parts[index] == "nickname":
            pieces.append(r"(?P<nickname>.+?)")

    pattern = "".join(pieces)
    try:
        compiled = re.compile(pattern, re.IGNORECASE)
    except re.error as exc:  # pragma: no cover - guarded by construction
        raise TemplateError(f"Could not compile the pattern: {exc}") from exc
    return ParsedTemplate(template=cleaned, regex=compiled)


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
