"""Identity and session isolation for hosted deployments.

In local mode (default) the app uses a single vault and no authentication header.
In hosted mode (BUNNYPSYCH_AUTH_MODE=hosted) the reverse proxy must authenticate
the request and set ``X-BunnyPsych-User`` to a verified user identifier. That header
is *never* trusted unless hosted mode is explicitly enabled, and it is stripped by
the proxy before requests reach this app.
"""

from __future__ import annotations

import os
import re

import streamlit as st

HOSTED_HEADER = "X-BunnyPsych-User"
_USER_RE = re.compile(r"^[A-Za-z0-9._@+-]{1,254}$")

# State cached across reruns must be cleared when the active identity changes.
_USER_STATE_KEYS = (
    "vault",
    "vault_user",
    "google_auth_url",
    "google_redirect_uri",
    "google_calendars",
    "sync_layer_id",
    "calendar_preview",
    "_flash",
)


def is_hosted() -> bool:
    """Return whether the app is running behind an authenticating proxy."""
    return os.environ.get("BUNNYPSYCH_AUTH_MODE", "").strip().lower() == "hosted"


def user_from_headers(headers: dict[str, str] | object) -> str | None:
    """Extract and validate the user ID from proxy-supplied headers."""
    try:
        user = (headers.get(HOSTED_HEADER) or "").strip()  # type: ignore[attr-defined]
    except (AttributeError, TypeError):
        return None
    if not user or not _USER_RE.fullmatch(user):
        return None
    return user


def current_user() -> str | None:
    """Return the authenticated user ID in hosted mode, or None in local mode."""
    if not is_hosted():
        return None
    try:
        headers = st.context.headers
    except Exception:  # noqa: BLE001 - headers are unavailable in AppTest
        return None
    return user_from_headers(headers)


def clear_user_state() -> None:
    """Forget cached vault and per-user UI state."""
    for key in _USER_STATE_KEYS:
        st.session_state.pop(key, None)


def render_unauthorized() -> None:
    """Show the gate when hosted mode has no verified identity."""
    st.title("🔒 BunnyPsych")
    st.error("Authentication required. Please sign in through your provider.")
    st.caption("Direct access to this service is not permitted.")
