"""Consume the Google OAuth redirect when the app is opened with ?code=... ."""

from __future__ import annotations

import streamlit as st

from bunnypsych import google_oauth
from bunnypsych.providers.base import ProviderError
from bunnypsych.ui.common import flash
from bunnypsych.vault import Vault


def handle(vault: Vault) -> None:
    params = st.query_params
    error = params.get("error")
    code = params.get("code")
    state = params.get("state")
    if not error and not code:
        return

    try:
        if error:
            flash(f"Google login was cancelled: {error}", "error")
        elif not code or not state:
            flash("Google login returned an incomplete response. Please try again.", "error")
        else:
            try:
                account = google_oauth.complete(vault, code, state)
            except (ProviderError, OSError, ValueError) as exc:
                flash(f"Google login failed: {exc}", "error")
            else:
                st.session_state.pop("google_auth_url", None)
                who = account.email or "your Google account"
                flash(f"Connected {who}.")
    finally:
        st.query_params.clear()
