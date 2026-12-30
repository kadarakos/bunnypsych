"""Project paths and runtime configuration."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"
CONFIG_DIR = ROOT_DIR / "config"


def _load_dotenv() -> None:
    """Load .env file from project root if present."""
    env_path = ROOT_DIR / ".env"
    if not env_path.exists():
        return
    try:
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" in line:
                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                if key and key not in os.environ:
                    os.environ[key] = value
    except OSError:
        pass


_load_dotenv()


def _load_config_file() -> dict:
    """Load config from config/google_oauth.json or config.json if present."""
    for name in ("google_oauth.json", "config.json"):
        path = CONFIG_DIR / name
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return data
            except (OSError, ValueError, json.JSONDecodeError):
                pass
    return {}


_CONFIG = _load_config_file()


def vault_dir() -> Path:
    """Directory holding per-user encrypted vaults in hosted mode."""
    override = os.environ.get("BUNNYPSYCH_VAULT_DIR")
    return Path(override) if override else DATA_DIR / "vaults"


def vault_path(user_id: str | None = None) -> Path:
    """Resolve the vault path.

    Local mode uses ``BUNNYPSYCH_VAULT`` or ``data/vault.bpv``. In hosted mode,
    ``user_id`` selects a stable, hashed per-user vault file so tenants never share
    encrypted data or OAuth state.
    """
    if user_id:
        digest = hashlib.sha256(user_id.encode("utf-8")).hexdigest()[:32]
        return vault_dir() / f"{digest}.bpv"
    override = os.environ.get("BUNNYPSYCH_VAULT")
    return Path(override) if override else DATA_DIR / "vault.bpv"


def mock_calendar_path() -> Path:
    override = os.environ.get("BUNNYPSYCH_MOCK_CALENDAR")
    return Path(override) if override else DATA_DIR / "mock_calendar.json"


def google_client_id() -> str:
    """OAuth client ID from environment or config file."""
    return (
        os.environ.get("BUNNYPSYCH_GOOGLE_CLIENT_ID", "")
        or os.environ.get("GOOGLE_CLIENT_ID", "")
        or _CONFIG.get("google_client_id", "")
        or _CONFIG.get("client_id", "")
    )


def google_client_secret() -> str:
    """OAuth client secret from environment or config file."""
    return (
        os.environ.get("BUNNYPSYCH_GOOGLE_CLIENT_SECRET", "")
        or os.environ.get("GOOGLE_CLIENT_SECRET", "")
        or _CONFIG.get("google_client_secret", "")
        or _CONFIG.get("client_secret", "")
    )


def google_redirect_uri() -> str:
    """OAuth redirect URI from environment or config file."""
    return (
        os.environ.get("BUNNYPSYCH_GOOGLE_REDIRECT_URI", "")
        or os.environ.get("GOOGLE_REDIRECT_URI", "")
        or _CONFIG.get("google_redirect_uri", "")
        or _CONFIG.get("redirect_uri", "")
    )
