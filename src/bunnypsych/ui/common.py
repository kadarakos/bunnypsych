"""Shared Streamlit helpers."""

from __future__ import annotations

from typing import Literal

import streamlit as st
from pydantic import ValidationError

FlashKind = Literal["success", "info", "warning", "error"]
_FLASH_KEY = "_flash"


def flash(message: str, kind: FlashKind = "success") -> None:
    """Queue a message that survives the next rerun."""
    messages: list[tuple[FlashKind, str]] = st.session_state.setdefault(_FLASH_KEY, [])
    messages.append((kind, message))


def show_flash() -> None:
    messages: list[tuple[FlashKind, str]] = st.session_state.pop(_FLASH_KEY, [])
    for kind, message in messages:
        if kind == "success":
            st.success(message)
        elif kind == "info":
            st.info(message)
        elif kind == "warning":
            st.warning(message)
        else:
            st.error(message)


def show_validation_error(exc: ValidationError, prefix: str = "Could not save") -> None:
    st.error(prefix)
    for error in exc.errors():
        location = " → ".join(str(part) for part in error["loc"]) or "value"
        st.caption(f"**{location}**: {error['msg']}")


def describe_vault_size(vault) -> str:
    try:
        size = vault.path.stat().st_size
    except OSError:
        return "unknown size"
    return f"{size / 1024:.1f} KB"
