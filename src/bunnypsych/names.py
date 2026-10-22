"""Name normalization shared by matching, the parser, and the models."""

from __future__ import annotations

import re
import unicodedata

_EDGE_PUNCTUATION = " \t\r\n.,;:!?()[]{}<>\"'`-–—|/\\"


def normalize_name(value: str) -> str:
    """Return a stable comparison key for a nickname or client name.

    Unicode is normalized, case is folded, whitespace is collapsed, and
    surrounding punctuation is removed. Internal punctuation is preserved so
    that different people are not accidentally merged.
    """
    text = unicodedata.normalize("NFKC", value or "").casefold()
    text = re.sub(r"\s+", " ", text).strip()
    return text.strip(_EDGE_PUNCTUATION)
