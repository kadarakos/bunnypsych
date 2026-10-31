"""Calendar settings: Google login, calendar layers, and title patterns."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import streamlit as st
from pydantic import ValidationError

from bunnypsych import config, google_oauth
from bunnypsych.models import CalendarLayer, CalendarSettings
from bunnypsych.patterns import TemplateError, match_any
from bunnypsych.providers import (
    PROVIDER_LABELS,
    CalendarInfo,
    build_provider,
    provider_account,
)
from bunnypsych.providers.base import NotConfigured, ProviderError
from bunnypsych.ui.common import flash, show_validation_error
from bunnypsych.vault import Vault


def detected_redirect_uri() -> str:
    """Best-effort redirect URI for the Google consent screen."""
    # Prefer config/env first
    cfg_uri = config.google_redirect_uri()
    if cfg_uri:
        return cfg_uri
    try:
        headers = st.context.headers
        host = headers.get("Host") or "127.0.0.1:8501"
        scheme = headers.get("X-Forwarded-Proto") or "http"
    except Exception:  # noqa: BLE001 - headers are unavailable in AppTest
        return "http://127.0.0.1:8501/"
    return f"{scheme}://{host}/"


def _save(vault: Vault, action: str, message: str) -> None:
    try:
        vault.record(action)
        vault.save()
    except OSError as exc:
        st.error(f"Could not write the vault: {exc}")
        return
    flash(message)
    st.rerun()


def render_google(vault: Vault) -> None:
    st.subheader("Google account")
    st.caption(
        "BunnyPsych reads events with the read-only Calendar scope. Nothing is written back."
    )
    calendar = vault.settings.calendar
    account = calendar.google_account
    redirect_uri = calendar.google_redirect_uri or detected_redirect_uri()

    if account is None:
        st.info("No Google account is connected yet.")
    else:
        st.success(f"Connected as {account.email or 'Google account'}")
        if account.expires_at:
            expires = datetime.fromtimestamp(account.expires_at, tz=UTC)
            st.caption(
                "Access token refreshes automatically "
                f"(current one expires {expires:%Y-%m-%d %H:%M} UTC)."
            )
        left, right = st.columns(2)
        if left.button("Test connection", key="google_test", width="stretch"):
            try:
                provider = build_provider("google", vault.settings)
                calendars = provider.list_calendars()
            except (ProviderError, OSError, ValueError) as exc:
                st.error(str(exc))
            else:
                refreshed = provider_account(provider)
                if refreshed is not None and refreshed != calendar.google_account:
                    calendar.google_account = refreshed
                    vault.save()
                st.success(f"Google connection works. {len(calendars)} calendar(s) visible.")
        if right.button("Disconnect", key="google_disconnect", width="stretch"):
            google_oauth.disconnect(vault)
            st.session_state.pop("google_auth_url", None)
            st.session_state.pop("google_calendars", None)
            flash("Google account disconnected.")
            st.rerun()

    has_config_creds = bool(config.google_client_id() and config.google_client_secret())
    if has_config_creds:
        st.info(
            "Using Google OAuth credentials from configuration "
            "(config/google_oauth.json or .env)."
        )
    with st.expander(
        "OAuth client settings", expanded=(account is None and not has_config_creds)
    ):
        st.caption(
            "Create an OAuth client of type **Web application** in Google Cloud, enable the "
            "Google Calendar API, and register the redirect URI shown below."
        )
        if has_config_creds:
            st.caption("Credentials are loaded from config. You can override them here if needed.")
        with st.form("google_oauth_client"):
            client_id = st.text_input(
                "Client ID", value=calendar.google_client_id or config.google_client_id()
            )
            client_secret = st.text_input(
                "Client secret",
                value=calendar.google_client_secret or config.google_client_secret(),
                type="password",
            )
            redirect = st.text_input(
                "Redirect URI",
                value=calendar.google_redirect_uri or config.google_redirect_uri(),
                placeholder=detected_redirect_uri(),
                help="Leave blank to use the URI detected from the current browser URL.",
            )
            submitted = st.form_submit_button("Save OAuth client", type="primary")

        st.caption(f"Register this exact redirect URI: `{detected_redirect_uri()}`")

        if submitted:
            calendar.google_client_id = client_id
            calendar.google_client_secret = client_secret
            calendar.google_redirect_uri = redirect
            _save(vault, "settings_updated", "Google OAuth client saved.")

    if account is None:
        st.write("")
        if st.button("Connect Google account", type="primary", key="google_connect"):
            try:
                url = google_oauth.begin(vault, redirect_uri)
            except (NotConfigured, ProviderError, OSError) as exc:
                st.error(str(exc))
            else:
                st.session_state["google_auth_url"] = url
                st.session_state["google_redirect_uri"] = redirect_uri
                st.rerun()

        auth_url = st.session_state.get("google_auth_url")
        if auth_url:
            st.link_button("Open Google consent page", auth_url, type="primary")
            st.caption(
                "After consent, Google returns to this app and the account is stored encrypted "
                "in the vault."
            )
            if st.button("Cancel Google login", key="google_cancel"):
                st.session_state.pop("google_auth_url", None)
                st.rerun()


def _pattern_tester(patterns: list[str], key: str) -> None:
    sample = st.text_input(
        "Try a title",
        value="Session with Anna.",
        key=f"{key}_sample",
        help="Nothing is saved or ingested; this only previews the pattern.",
    )
    if not sample.strip():
        return
    try:
        matched = match_any(patterns, sample)
    except TemplateError as exc:
        st.error(str(exc))
        return
    if matched is None:
        st.warning("No pattern matches this title.")
    else:
        template, fields = matched
        st.success(f"Matched `{template}` → nickname = **{fields.get('nickname', '')}**")


def _replace_layer(vault: Vault, updated: CalendarLayer) -> None:
    layers = vault.settings.calendar.layers
    for index, layer in enumerate(layers):
        if layer.id == updated.id:
            layers[index] = updated
            break
    else:
        layers.append(updated)


def _layer_card(vault: Vault, layer: CalendarLayer) -> None:
    title = f"{layer.label} · {PROVIDER_LABELS.get(layer.provider, layer.provider)}"
    if not layer.enabled:
        title += " (disabled)"
    key = f"layer_{layer.id}"

    with st.expander(title):
        st.caption(f"Calendar ID: `{layer.calendar_id}`")
        enabled = st.checkbox("Enabled", value=layer.enabled, key=f"{key}_enabled")
        label = st.text_input("Label", value=layer.label, key=f"{key}_label")
        timezone = st.text_input(
            "Timezone override",
            value=layer.timezone,
            placeholder=vault.settings.calendar.timezone,
            key=f"{key}_timezone",
            help="Leave blank to use the sync timezone.",
        )
        patterns_text = st.text_area(
            "Title patterns (one per line)",
            value="\n".join(layer.patterns),
            height=130,
            key=f"{key}_patterns",
            help=(
                "Literal text plus the placeholder (nickname). Leave empty to match all events. "
                "Patterns are tried in order; the first match wins. "
                "Everything except (nickname) is literal, not regex."
            ),
        )
        patterns = [line.strip() for line in patterns_text.splitlines() if line.strip()]
        if patterns:
            _pattern_tester(patterns, key)
        else:
            st.caption("No patterns set — all events from this calendar will be matched.")

        left, right = st.columns(2)
        if left.button("Save layer", key=f"{key}_save", type="primary", width="stretch"):
            try:
                updated = CalendarLayer(
                    id=layer.id,
                    provider=layer.provider,
                    calendar_id=layer.calendar_id,
                    label=label,
                    timezone=timezone,
                    patterns=patterns,
                    enabled=enabled,
                )
            except ValidationError as exc:
                show_validation_error(exc)
            else:
                _replace_layer(vault, updated)
                _save(vault, "calendar_layer_updated", f"Calendar layer {updated.label} saved.")

        confirm_key = f"{key}_confirm_remove"
        if right.button("Remove layer", key=f"{key}_remove", width="stretch"):
            st.session_state[confirm_key] = True
        if st.session_state.get(confirm_key):
            st.warning(
                "Remove this layer? Appointments already in the vault stay there, including "
                "invoiced ones."
            )
            if st.button("Yes, remove this layer", key=f"{key}_remove_yes", type="primary"):
                vault.settings.calendar.layers = [
                    item for item in vault.settings.calendar.layers if item.id != layer.id
                ]
                st.session_state.pop(confirm_key, None)
                _save(vault, "calendar_layer_removed", layer.label)


def _google_calendar_options(vault: Vault) -> list[CalendarInfo]:
    if vault.settings.calendar.google_account is None:
        st.info("Connect a Google account above before adding a Google calendar.")
        return []
    if st.button("Load Google calendars", key="load_google_calendars"):
        try:
            provider = build_provider("google", vault.settings)
            calendars = provider.list_calendars()
        except (ProviderError, OSError, ValueError) as exc:
            st.error(str(exc))
            return []
        refreshed = provider_account(provider)
        if refreshed is not None and refreshed != vault.settings.calendar.google_account:
            vault.settings.calendar.google_account = refreshed
            vault.save()
        st.session_state["google_calendars"] = calendars
    return list(st.session_state.get("google_calendars", []))


def _add_layer(vault: Vault) -> None:
    with st.expander("Add a calendar layer", expanded=not vault.settings.calendar.layers):
        provider = st.selectbox(
            "Provider",
            options=list(PROVIDER_LABELS),
            format_func=lambda value: PROVIDER_LABELS.get(value, value),
            key="add_layer_provider",
        )

        calendars: list = []
        if provider == "mock":
            try:
                calendars = build_provider("mock", vault.settings).list_calendars()
            except (ProviderError, OSError, ValueError) as exc:
                st.error(str(exc))
        else:
            calendars = _google_calendar_options(vault)

        if not calendars:
            st.caption("No calendar selected yet.")
            return

        labels = {f"{item.label} — {item.id}": item for item in calendars}
        choice = st.selectbox(
            "Calendar",
            options=list(labels),
            key="add_layer_calendar",
        )
        selected = labels[choice]

        st.caption(
            "Patterns are tried in order. Use `(nickname)` for the part that changes; "
            "everything else is literal text."
        )
        label = st.text_input(
            "Layer label",
            value=selected.label,
            key=f"add_layer_label_{selected.id}",
        )
        patterns_text = st.text_area(
            "Title patterns (one per line)",
            value="",
            height=120,
            key="add_layer_patterns",
            help=(
                "Example: `Session with (nickname).` matches 'Session with Anna.' and stores "
                "'Anna' as the nickname. Leave empty to match all events."
            ),
        )
        patterns = [line.strip() for line in patterns_text.splitlines() if line.strip()]
        if patterns:
            _pattern_tester(patterns, "add_layer")
        else:
            st.caption("No patterns set — all events will be matched.")

        if st.button("Add calendar layer", type="primary", key="add_layer_submit"):
            try:
                layer = CalendarLayer(
                    provider=provider,
                    calendar_id=selected.id,
                    label=label,
                    timezone=selected.timezone,
                    patterns=patterns,
                    enabled=True,
                )
            except ValidationError as exc:
                show_validation_error(exc)
            else:
                vault.settings.calendar.layers.append(layer)
                _save(vault, "calendar_layer_added", f"{layer.label} ({layer.provider})")


def render_layers(vault: Vault) -> None:
    st.subheader("Calendar layers")
    st.caption(
        "A layer is one calendar plus the title patterns that mark a session as billable. "
        "Events that match no pattern are skipped."
    )
    for layer in list(vault.settings.calendar.layers):
        _layer_card(vault, layer)
    if not vault.settings.calendar.layers:
        st.info("No calendar layers yet.")
    _add_layer(vault)


def render_defaults(vault: Vault) -> None:
    settings = vault.settings.calendar
    st.subheader("Sync defaults")
    st.caption("These apply to every calendar layer unless the layer overrides its timezone.")

    with st.form("calendar_settings"):
        left, right = st.columns(2)
        timezone = left.text_input("Timezone", value=settings.timezone)
        ignore_titles = right.text_input(
            "Ignore title pattern (regex)",
            value=settings.ignore_titles,
            help="Matching nicknames are stored as ignored instead of billable. This one is regex.",
        )

        left, middle, right = st.columns(3)
        ignore_all_day = left.checkbox("Ignore all-day events", value=settings.ignore_all_day)
        lookback = middle.number_input(
            "Look back (days)",
            min_value=1,
            max_value=730,
            value=settings.lookback_days,
            step=1,
        )
        lookahead = right.number_input(
            "Look ahead (days)",
            min_value=0,
            max_value=365,
            value=settings.lookahead_days,
            step=1,
        )

        noise = st.text_area(
            "Nickname noise (one per line)",
            value="\n".join(settings.nickname_noise),
            height=160,
            help="Removed from parsed nicknames, for example “online” or “first session”.",
        )
        submitted = st.form_submit_button("Save sync defaults", type="primary")

    if not submitted:
        return

    try:
        ZoneInfo(timezone)
    except ZoneInfoNotFoundError, ValueError:
        st.error(f"Unknown timezone: {timezone}")
        return
    try:
        re.compile(ignore_titles)
    except re.error as exc:
        st.error(f"Invalid ignore pattern: {exc}")
        return

    payload = settings.model_dump()
    payload.update(
        timezone=timezone,
        ignore_titles=ignore_titles,
        ignore_all_day=ignore_all_day,
        lookback_days=int(lookback),
        lookahead_days=int(lookahead),
        nickname_noise=[line.strip() for line in noise.splitlines() if line.strip()],
    )
    try:
        updated = CalendarSettings.model_validate(payload)
    except ValidationError as exc:
        show_validation_error(exc)
        return
    vault.data.settings.calendar = updated
    _save(vault, "settings_updated", "Calendar settings saved.")
