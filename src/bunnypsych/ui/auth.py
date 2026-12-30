"""Unlock or create the encrypted vault."""

from __future__ import annotations

import threading
import time
from pathlib import Path

import streamlit as st

from bunnypsych.crypto import MIN_PASSPHRASE_LENGTH, WrongPassphrase
from bunnypsych.vault import Vault, VaultError, VaultExists

HOSTED_MIN_PASSPHRASE_LENGTH = 12
_MAX_ATTEMPTS = 8
_WINDOW_SECONDS = 600
_attempts: dict[str, list[float]] = {}
_attempts_lock = threading.Lock()


def _throttled(key: str) -> bool:
    now = time.monotonic()
    with _attempts_lock:
        recent = [t for t in _attempts.get(key, []) if now - t < _WINDOW_SECONDS]
        _attempts[key] = recent
        return len(recent) >= _MAX_ATTEMPTS


def _record_failure(key: str) -> None:
    now = time.monotonic()
    with _attempts_lock:
        recent = [t for t in _attempts.get(key, []) if now - t < _WINDOW_SECONDS]
        recent.append(now)
        _attempts[key] = recent


def _clear_failures(key: str) -> None:
    with _attempts_lock:
        _attempts.pop(key, None)


def render(
    path: Path,
    *,
    hosted: bool = False,
    user_id: str | None = None,
) -> Vault | None:
    """Render the unlock/create form for one user's vault."""
    min_length = HOSTED_MIN_PASSPHRASE_LENGTH if hosted else MIN_PASSPHRASE_LENGTH
    attempt_key = user_id or "local"

    st.title("🐰 BunnyPsych")
    st.caption("Encrypted, local invoicing workflow for a private practice.")
    st.write("")

    _, middle, _ = st.columns([1, 1.4, 1])

    if path.exists():
        with middle:
            st.subheader("Unlock your vault")
            st.caption("The passphrase is never stored. It only decrypts your encrypted vault.")
            if hosted:
                st.caption(f"Signed in as `{user_id}`.")
            with st.form("unlock_vault"):
                passphrase = st.text_input("Passphrase", type="password")
                submitted = st.form_submit_button("Unlock", type="primary", width="stretch")
            if submitted:
                if _throttled(attempt_key):
                    st.error("Too many unlock attempts. Try again in a few minutes.")
                else:
                    try:
                        vault = Vault.unlock(path, passphrase)
                    except WrongPassphrase:
                        _record_failure(attempt_key)
                        st.error("Wrong passphrase, or the vault has been tampered with.")
                    except (VaultError, OSError) as exc:
                        st.error(str(exc))
                    else:
                        _clear_failures(attempt_key)
                        return vault
    else:
        with middle:
            st.subheader("Create your vault")
            st.caption(
                "This creates a new encrypted vault. Use a long passphrase and store it "
                "somewhere safe — losing it means losing the data."
            )
            if hosted:
                st.caption(f"Signed in as `{user_id}`.")
            with st.form("create_vault"):
                passphrase = st.text_input(
                    "Passphrase",
                    type="password",
                    help=f"At least {min_length} characters.",
                )
                confirm = st.text_input("Confirm passphrase", type="password")
                submitted = st.form_submit_button("Create vault", type="primary", width="stretch")
            if submitted:
                if passphrase != confirm:
                    st.error("The passphrases do not match.")
                elif len(passphrase) < min_length:
                    st.error(f"Use at least {min_length} characters.")
                else:
                    try:
                        return Vault.create(path, passphrase)
                    except VaultExists as exc:
                        st.error(str(exc))
                    except (VaultError, ValueError, OSError) as exc:
                        st.error(str(exc))

    st.write("")
    if not hosted:
        st.caption(f"Vault file: `{path}`")
        st.caption("Local only. Nothing is uploaded.")
    return None
