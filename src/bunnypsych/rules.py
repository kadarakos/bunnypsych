"""Default ingestion rules, shared by the mock and Google adapters."""

from __future__ import annotations

DEFAULT_IGNORE_TITLES = r"^(block|hold|busy|unavailable|szünet|ebéd)$"

DEFAULT_NICKNAME_NOISE = (
    "initial consultation",
    "initial session",
    "first session",
    "google meet",
    "in person",
    "in-person",
    "consultation",
    "video call",
    "személyes",
    "session",
    "online",
    "teams",
    "zoom",
    "meet",
)
