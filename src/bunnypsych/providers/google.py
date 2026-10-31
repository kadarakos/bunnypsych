"""Google Calendar provider (read-only) with an installed-app OAuth flow."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from datetime import time as dt_time
from zoneinfo import ZoneInfo

from bunnypsych.models import GoogleAccount
from bunnypsych.providers.base import (
    CalendarEvent,
    CalendarInfo,
    ProviderAuthError,
    ProviderError,
)

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
CALENDAR_LIST_URL = "https://www.googleapis.com/calendar/v3/users/me/calendarList"
CALENDAR_EVENTS_URL = "https://www.googleapis.com/calendar/v3/calendars/{calendar_id}/events"

SCOPE = "openid email https://www.googleapis.com/auth/calendar.readonly"
_TIMEOUT = 30


def _form_post(url: str, fields: dict[str, str]) -> dict:
    body = urllib.parse.urlencode(fields).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    return _read_json(request, auth=True)


def _read_json(request: urllib.request.Request, *, auth: bool = False) -> dict:
    try:
        with urllib.request.urlopen(request, timeout=_TIMEOUT) as response:  # noqa: S310
            payload = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            data = json.loads(exc.read().decode("utf-8"))
            if isinstance(data, dict):
                detail = str(data.get("error_description") or "")
                error = data.get("error")
                if not detail and isinstance(error, dict):
                    detail = str(error.get("message") or "")
                elif not detail and isinstance(error, str):
                    detail = error
        except ValueError, OSError:
            pass
        if auth:
            raise ProviderAuthError(
                f"Google rejected the request ({exc.code}). {detail or 'Please reconnect.'}"
            ) from exc
        raise ProviderError(f"Google API error {exc.code}. {detail}".strip()) from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise ProviderError(f"Could not reach Google: {exc}") from exc

    try:
        data = json.loads(payload)
    except ValueError as exc:
        raise ProviderError("Google returned a response that was not JSON.") from exc
    if not isinstance(data, dict):
        raise ProviderError("Google returned an unexpected response.")
    return data


def build_auth_url(client_id: str, redirect_uri: str, state: str) -> str:
    """Build the authorization-code consent URL for the OAuth client."""
    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": SCOPE,
        "access_type": "offline",
        "include_granted_scopes": "true",
        "prompt": "consent",
        "state": state,
    }
    return f"{AUTH_URL}?{urllib.parse.urlencode(params)}"


def _user_email(access_token: str) -> str:
    request = urllib.request.Request(
        USERINFO_URL,
        headers={"Authorization": f"Bearer {access_token}"},
    )
    try:
        return str(_read_json(request).get("email") or "")
    except ProviderError:
        return ""


def exchange_code(
    client_id: str,
    client_secret: str,
    redirect_uri: str,
    code: str,
) -> GoogleAccount:
    """Exchange an authorization code for access and refresh tokens."""
    data = _form_post(
        TOKEN_URL,
        {
            "code": code,
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
        },
    )
    access_token = data.get("access_token")
    if not access_token:
        raise ProviderAuthError("Google did not return an access token.")
    expires_in = int(data.get("expires_in", 3600))
    scopes = [scope for scope in str(data.get("scope", "")).split() if scope]
    return GoogleAccount(
        email=_user_email(access_token),
        access_token=access_token,
        refresh_token=str(data.get("refresh_token", "")),
        expires_at=int(time.time()) + expires_in - 60,
        scopes=scopes,
    )


def refresh_account(account: GoogleAccount, client_id: str, client_secret: str) -> GoogleAccount:
    """Return an account with a fresh access token."""
    if not account.refresh_token:
        raise ProviderAuthError("The Google login has no refresh token. Please reconnect.")
    data = _form_post(
        TOKEN_URL,
        {
            "client_id": client_id,
            "client_secret": client_secret,
            "refresh_token": account.refresh_token,
            "grant_type": "refresh_token",
        },
    )
    access_token = data.get("access_token")
    if not access_token:
        raise ProviderAuthError("Google did not return a refreshed access token.")
    expires_in = int(data.get("expires_in", 3600))
    return account.model_copy(
        update={
            "access_token": access_token,
            "expires_at": int(time.time()) + expires_in - 60,
            "refresh_token": str(data.get("refresh_token", account.refresh_token)),
        }
    )


def _iso_day(day: date, tz: ZoneInfo) -> str:
    return datetime.combine(day, dt_time.min, tzinfo=tz).isoformat()


def _parse_google_datetime(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


class GoogleProvider:
    """Read-only Google Calendar plugin."""

    name = "google"

    def __init__(
        self,
        account: GoogleAccount,
        *,
        client_id: str,
        client_secret: str,
        timezone: str,
    ) -> None:
        self.account = account
        self._client_id = client_id
        self._client_secret = client_secret
        try:
            self._tz = ZoneInfo(timezone)
        except Exception as exc:  # noqa: BLE001 - a bad setting should be readable
            raise ProviderError(f"Unknown timezone: {timezone}") from exc

    def _access_token(self) -> str:
        if self.account.expires_at > int(time.time()) + 30 and self.account.access_token:
            return self.account.access_token
        self.account = refresh_account(self.account, self._client_id, self._client_secret)
        return self.account.access_token

    def _get(self, url: str, params: dict[str, str]) -> dict:
        query = urllib.parse.urlencode(params)
        request = urllib.request.Request(
            f"{url}?{query}",
            headers={"Authorization": f"Bearer {self._access_token()}"},
        )
        return _read_json(request, auth=True)

    def list_calendars(self) -> list[CalendarInfo]:
        calendars: list[CalendarInfo] = []
        page_token = ""
        while True:
            params = {"minAccessRole": "reader", "maxResults": "250"}
            if page_token:
                params["pageToken"] = page_token
            data = self._get(CALENDAR_LIST_URL, params)
            for item in data.get("items") or []:
                identifier = item.get("id")
                if not identifier:
                    continue
                calendars.append(
                    CalendarInfo(
                        id=identifier,
                        label=str(item.get("summaryOverride") or item.get("summary") or identifier),
                        provider=self.name,
                        timezone=str(item.get("timeZone") or ""),
                        primary=bool(item.get("primary", False)),
                    )
                )
            page_token = str(data.get("nextPageToken") or "")
            if not page_token:
                break
        return calendars

    def fetch_events(self, calendar_id: str, start: date, end: date) -> list[CalendarEvent]:
        url = CALENDAR_EVENTS_URL.format(calendar_id=urllib.parse.quote(calendar_id, safe=""))
        time_min = _iso_day(start, self._tz)
        time_max = _iso_day(end + timedelta(days=1), self._tz)
        events: list[CalendarEvent] = []
        page_token = ""

        while True:
            params = {
                "timeMin": time_min,
                "timeMax": time_max,
                "singleEvents": "true",
                "orderBy": "startTime",
                "showDeleted": "false",
                "maxResults": "2500",
            }
            if page_token:
                params["pageToken"] = page_token
            data = self._get(url, params)
            for item in data.get("items") or []:
                event = self._to_event(calendar_id, item)
                if event is not None and start <= event.local_date <= end:
                    events.append(event)
            page_token = str(data.get("nextPageToken") or "")
            if not page_token:
                break
        return events

    def _to_event(self, calendar_id: str, item: dict) -> CalendarEvent | None:
        event_id = item.get("id")
        if not event_id:
            return None
        summary = str(item.get("summary") or "").strip()
        start_info = item.get("start") or {}
        end_info = item.get("end") or {}

        if "date" in start_info:
            try:
                start_day = date.fromisoformat(start_info["date"])
            except TypeError, ValueError:
                return None
            start_dt = datetime.combine(start_day, dt_time.min, tzinfo=self._tz)
            end_dt = None
            if "date" in end_info:
                try:
                    end_day = date.fromisoformat(end_info["date"])
                    end_dt = datetime.combine(end_day, dt_time.min, tzinfo=self._tz)
                except TypeError, ValueError:
                    end_dt = None
            all_day = True
        elif "dateTime" in start_info:
            try:
                start_dt = _parse_google_datetime(start_info["dateTime"])
            except TypeError, ValueError:
                return None
            end_dt = None
            if "dateTime" in end_info:
                try:
                    end_dt = _parse_google_datetime(end_info["dateTime"])
                except TypeError, ValueError:
                    end_dt = None
            all_day = False
        else:
            return None

        return CalendarEvent(
            event_id=f"google:{calendar_id}:{event_id}",
            calendar_id=calendar_id,
            title=summary,
            start=start_dt,
            end=end_dt,
            all_day=all_day,
            status=str(item.get("status") or "confirmed"),
            etag=item.get("etag"),
            recurring_event_id=item.get("recurringEventId"),
        )
