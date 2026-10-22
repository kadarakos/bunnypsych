"""Project paths and runtime configuration."""

from __future__ import annotations

import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"


def vault_path() -> Path:
    """Resolve the vault path, allowing an override for tests and demos."""
    override = os.environ.get("BUNNYPSYCH_VAULT")
    return Path(override) if override else DATA_DIR / "vault.bpv"


def mock_calendar_path() -> Path:
    override = os.environ.get("BUNNYPSYCH_MOCK_CALENDAR")
    return Path(override) if override else DATA_DIR / "mock_calendar.json"
