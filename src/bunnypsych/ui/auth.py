"""Unlock or create the encrypted vault."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from bunnypsych.crypto import MIN_PASSPHRASE_LENGTH, WrongPassphrase
from bunnypsych.vault import Vault, VaultError, VaultExists


def render(path: Path) -> Vault | None:
    st.title("🐰 BunnyPsych")
    st.caption("Encrypted, local invoicing workflow for a private practice.")
    st.write("")

    _, middle, _ = st.columns([1, 1.4, 1])

    if path.exists():
        with middle:
            st.subheader("Unlock your vault")
            st.caption("The passphrase is never stored. It only decrypts the local vault file.")
            with st.form("unlock_vault"):
                passphrase = st.text_input("Passphrase", type="password")
                submitted = st.form_submit_button("Unlock", type="primary", width="stretch")
            if submitted:
                try:
                    return Vault.unlock(path, passphrase)
                except WrongPassphrase:
                    st.error("Wrong passphrase, or the vault has been tampered with.")
                except (VaultError, OSError) as exc:
                    st.error(str(exc))
    else:
        with middle:
            st.subheader("Create your vault")
            st.caption(
                "This creates a new encrypted vault. Use a long passphrase and store it "
                "somewhere safe — losing it means losing the data."
            )
            with st.form("create_vault"):
                passphrase = st.text_input(
                    "Passphrase",
                    type="password",
                    help=f"At least {MIN_PASSPHRASE_LENGTH} characters.",
                )
                confirm = st.text_input("Confirm passphrase", type="password")
                submitted = st.form_submit_button("Create vault", type="primary", width="stretch")
            if submitted:
                if passphrase != confirm:
                    st.error("The passphrases do not match.")
                elif len(passphrase) < MIN_PASSPHRASE_LENGTH:
                    st.error(f"Use at least {MIN_PASSPHRASE_LENGTH} characters.")
                else:
                    try:
                        return Vault.create(path, passphrase)
                    except VaultExists as exc:
                        st.error(str(exc))
                    except (VaultError, ValueError, OSError) as exc:
                        st.error(str(exc))

    st.write("")
    st.caption(f"Vault file: `{path}`")
    st.caption("Local only. Nothing is uploaded.")
    return None
