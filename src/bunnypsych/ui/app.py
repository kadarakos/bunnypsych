"""Streamlit application shell."""

from __future__ import annotations

import streamlit as st

from bunnypsych import __version__
from bunnypsych.config import vault_path
from bunnypsych.invoicing import unbilled_appointments
from bunnypsych.matching import unresolved_appointments
from bunnypsych.models import InvoiceStatus
from bunnypsych.ui import (
    auth,
    clients,
    inbox,
    invoices,
    oauth_callback,
    overview,
    settings,
)
from bunnypsych.ui.common import show_flash
from bunnypsych.vault import Vault

_CSS = """
<style>
    .block-container { padding-top: 2.2rem; max-width: 1120px; }
    section[data-testid="stSidebar"] { background: #F1EDE4; }
    section[data-testid="stSidebar"] h2 { margin-bottom: 0.1rem; }
    div[data-testid="stMetric"] {
        background: #FFFFFF;
        border: 1px solid #E2DCD0;
        border-radius: 10px;
        padding: 0.8rem 1rem;
    }
    div[data-testid="stForm"] {
        background: #FFFFFF;
        border: 1px solid #E2DCD0;
        border-radius: 12px;
        padding: 1.2rem 1.2rem 0.4rem;
    }
    .st-key-practice_iban input,
    .st-key-practice_bic input {
        text-transform: uppercase;
    }
</style>
"""


def _sidebar(vault: Vault) -> str:
    with st.sidebar:
        st.markdown("## 🐰 BunnyPsych")
        st.caption(f"v{__version__} · local POC")
        page = st.radio(
            "Page",
            options=["Overview", "Inbox", "Invoices", "Clients", "Settings"],
            index=0,
            label_visibility="collapsed",
            key="nav_page",
        )
        st.divider()
        counts = vault.counts()
        client_count = counts["clients"]
        appointment_count = counts["appointments"]
        unresolved_count = len(unresolved_appointments(vault.data.appointments))
        unbilled_count = len(unbilled_appointments(vault))
        draft_count = sum(
            1 for invoice in vault.data.invoices if invoice.status is InvoiceStatus.DRAFT
        )
        st.caption(
            f"{client_count} client{'s' if client_count != 1 else ''} · "
            f"{appointment_count} appointment{'s' if appointment_count != 1 else ''}"
        )
        st.caption(
            f"{unresolved_count} to resolve · {unbilled_count} unbilled · "
            f"{draft_count} draft{'s' if draft_count != 1 else ''}"
        )
        st.caption(f"Vault: `{vault.path.name}`")
        if st.button("Lock vault", width="stretch"):
            st.session_state.pop("vault", None)
            st.rerun()
        st.divider()
        st.caption("Next slice: PDF and Proton mail drafts.")
    return str(page)


def main() -> None:
    st.set_page_config(
        page_title="BunnyPsych",
        page_icon="🐰",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    st.markdown(_CSS, unsafe_allow_html=True)

    vault = st.session_state.get("vault")
    if vault is None:
        unlocked = auth.render(vault_path())
        if unlocked is None:
            st.stop()
        st.session_state["vault"] = unlocked
        vault = unlocked

    oauth_callback.handle(vault)

    page = _sidebar(vault)
    show_flash()

    if page == "Overview":
        overview.render(vault)
    elif page == "Inbox":
        inbox.render(vault)
    elif page == "Invoices":
        invoices.render(vault)
    elif page == "Clients":
        clients.render(vault)
    else:
        settings.render(vault)
