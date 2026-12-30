"""Streamlit application shell."""

from __future__ import annotations

import streamlit as st

from bunnypsych import __version__, identity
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
    :root {
        --bp-bg: #151311;
        --bp-panel: #1c1916;
        --bp-panel-2: #211d19;
        --bp-border: #332d26;
        --bp-border-soft: #2a2520;
        --bp-text: #d8d2c8;
        --bp-muted: #9a9286;
        --bp-accent: #b88f3a;
        --bp-accent-dim: #8f7030;
        --bp-ok: #7f9a6a;
        --bp-warn: #c08a4a;
    }

    html, body, [class*="css"] {
        font-family: ui-sans-serif, system-ui, sans-serif;
    }
    .block-container { padding-top: 1.8rem; max-width: 1120px; }

    /* Sidebar: instrument-panel feel */
    section[data-testid="stSidebar"] {
        background: linear-gradient(180deg, #191613 0%, #141311 100%);
        border-right: 1px solid var(--bp-border);
    }
    section[data-testid="stSidebar"] h2 {
        margin-bottom: 0.1rem;
        font-family: ui-monospace, monospace;
        font-weight: 500;
        letter-spacing: 0.01em;
        color: var(--bp-text);
    }
    section[data-testid="stSidebar"] .stCaption,
    section[data-testid="stSidebar"] [data-testid="stCaptionContainer"] {
        color: var(--bp-muted);
        font-family: ui-monospace, monospace;
        font-size: 0.78rem;
    }

    /* Metrics: mechanical readouts */
    div[data-testid="stMetric"] {
        background: var(--bp-panel);
        border: 1px solid var(--bp-border);
        border-left: 2px solid var(--bp-accent-dim);
        border-radius: 4px;
        padding: 0.75rem 0.95rem;
    }
    div[data-testid="stMetric"] label {
        font-family: ui-monospace, monospace !important;
        font-size: 0.72rem !important;
        letter-spacing: 0.04em;
        text-transform: uppercase;
        color: var(--bp-muted) !important;
    }
    div[data-testid="stMetric"] [data-testid="stMetricValue"] {
        font-family: ui-monospace, monospace;
        color: var(--bp-text);
    }

    /* Forms & inputs: utilitarian panels */
    div[data-testid="stForm"] {
        background: var(--bp-panel);
        border: 1px solid var(--bp-border);
        border-radius: 4px;
        padding: 1.1rem 1.1rem 0.4rem;
    }
    div[data-baseweb="input"] > div,
    div[data-baseweb="select"] > div,
    div[data-baseweb="base-input"] > div,
    textarea {
        background-color: var(--bp-panel-2) !important;
        border-color: var(--bp-border-soft) !important;
        border-radius: 3px !important;
        color: var(--bp-text) !important;
    }

    /* Expanders: panel sections */
    details {
        background: var(--bp-panel);
        border: 1px solid var(--bp-border-soft);
        border-radius: 4px;
    }
    details > summary {
        font-family: ui-monospace, monospace;
        font-size: 0.88rem;
        color: var(--bp-text);
    }

    /* Buttons: mechanical */
    .stButton > button {
        border-radius: 3px;
        border: 1px solid var(--bp-border);
        font-family: ui-monospace, monospace;
        font-size: 0.84rem;
        letter-spacing: 0.01em;
    }
    .stButton > button[kind="primary"] {
        background: var(--bp-accent-dim);
        border-color: var(--bp-accent);
        color: #151311;
    }
    .stButton > button[kind="primary"]:hover {
        background: var(--bp-accent);
        border-color: var(--bp-accent);
        color: #151311;
    }

    /* Dividers and subtle chrome */
    hr { border-color: var(--bp-border-soft); }
    h1, h2, h3 {
        font-family: ui-monospace, monospace;
        font-weight: 500;
        letter-spacing: -0.01em;
    }
    code {
        font-family: ui-monospace, monospace;
        background: var(--bp-panel-2);
        color: var(--bp-accent);
        border: 1px solid var(--bp-border-soft);
        border-radius: 2px;
    }

    /* Tables/dataframes container tone */
    div[data-testid="stDataFrame"] {
        border: 1px solid var(--bp-border-soft);
        border-radius: 4px;
    }

    /* Radio (nav/settings selector): compact tool feel */
    div[role="radiogroup"] label {
        font-family: ui-monospace, monospace;
        font-size: 0.86rem;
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
            identity.clear_user_state()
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

    hosted = identity.is_hosted()
    user = identity.current_user()
    if hosted and user is None:
        identity.render_unauthorized()
        st.stop()

    previous_user = st.session_state.get("vault_user")
    if previous_user is not None and previous_user != user:
        identity.clear_user_state()

    vault = st.session_state.get("vault")
    if vault is None:
        unlocked = auth.render(vault_path(user), hosted=hosted, user_id=user)
        if unlocked is None:
            st.stop()
        st.session_state["vault"] = unlocked
        st.session_state["vault_user"] = user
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
