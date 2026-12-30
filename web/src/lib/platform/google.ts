/**
 * Read-only Google Calendar access straight from the browser.
 *
 * The access token lasts about an hour and is kept in memory only. There is no refresh token and
 * no client secret, so signing in again after a reload is expected.
 */

import type { CalendarEvent, CalendarProvider } from "../core/calendar";
import { addDays, midnight } from "../core/dates";

const API = "https://www.googleapis.com/calendar/v3";
const SCOPE = "https://www.googleapis.com/auth/calendar.readonly";
const SIGN_IN_SCRIPT = "https://accounts.google.com/gsi/client";
const EXPIRY_MARGIN_MS = 60_000;

interface TokenResponse {
  access_token?: string;
  expires_in?: string | number;
  scope?: string;
  error?: string;
  error_description?: string;
}
interface TokenClientConfig {
  client_id: string;
  scope: string;
  callback: (response: TokenResponse) => void;
  error_callback: (error: { type: string; message?: string }) => void;
}
declare global {
  interface Window {
    google?: {
      accounts: {
        oauth2: {
          initTokenClient(config: TokenClientConfig): { requestAccessToken(): void };
          revoke(token: string, done: () => void): void;
        };
      };
    };
  }
}

export class GoogleSignInRequired extends Error {
  constructor() {
    super("Your Google login has expired. Connect again.");
  }
}

let scriptLoading: Promise<void> | undefined;

/** Load Google's sign-in script early, so the popup opens directly from the user's click. */
export function loadGoogleSignIn(): Promise<void> {
  scriptLoading ??= new Promise<void>((resolve, reject) => {
    const script = document.createElement("script");
    script.src = SIGN_IN_SCRIPT;
    script.onload = () => resolve();
    script.onerror = () => {
      script.remove();
      scriptLoading = undefined;
      reject(new Error("Could not load Google sign-in. Check your connection or ad blocker."));
    };
    document.head.append(script);
  });
  return scriptLoading;
}

export interface GoogleToken {
  value: string;
  expiresAt: number;
}

export function isFresh(token: GoogleToken | null): token is GoogleToken {
  return token !== null && token.expiresAt - EXPIRY_MARGIN_MS > Date.now();
}

const POPUP_ERRORS: Record<string, string> = {
  popup_failed_to_open: "The Google window was blocked. Allow popups for this site and try again.",
  popup_closed: "The Google window was closed before finishing.",
};

export async function signInToGoogle(clientId: string): Promise<GoogleToken> {
  await loadGoogleSignIn();
  return new Promise((resolve, reject) => {
    const client = window.google!.accounts.oauth2.initTokenClient({
      client_id: clientId,
      scope: SCOPE,
      callback: ({ access_token, expires_in, scope, error, error_description }) => {
        if (!access_token) {
          reject(new Error(`Google sign-in failed: ${error_description ?? error ?? "no access was granted"}.`));
        } else if (!scope?.split(" ").includes(SCOPE)) {
          reject(new Error("Calendar access was not granted. Connect again and tick the calendar permission."));
        } else {
          resolve({ value: access_token, expiresAt: Date.now() + Number(expires_in) * 1000 });
        }
      },
      error_callback: ({ type, message }) =>
        reject(new Error(POPUP_ERRORS[type] ?? `Google sign-in failed: ${message ?? type}.`)),
    });
    client.requestAccessToken();
  });
}

export function signOutOfGoogle(token: GoogleToken): void {
  window.google?.accounts.oauth2.revoke(token.value, () => undefined);
}

interface EventTime {
  date?: string;
  dateTime?: string;
}
interface GoogleEvent {
  id?: string;
  summary?: string;
  status?: string;
  start?: EventTime;
  end?: EventTime;
  etag?: string;
  recurringEventId?: string;
}
interface GoogleCalendar {
  id?: string;
  summary?: string;
  summaryOverride?: string;
  timeZone?: string;
}

function toEvent(calendarId: string, timezone: string, item: GoogleEvent): CalendarEvent[] {
  const instant = (time?: EventTime) => time?.dateTime ?? (time?.date ? midnight(time.date, timezone) : null);
  const start = instant(item.start);
  if (!item.id || !start) return [];
  return [
    {
      event_id: `google:${calendarId}:${item.id}`,
      title: item.summary ?? "",
      start,
      end: instant(item.end),
      all_day: item.start?.date !== undefined,
      cancelled: item.status === "cancelled",
      etag: item.etag ?? null,
      recurring_event_id: item.recurringEventId ?? null,
    },
  ];
}

/** Calendar access using the token from `getToken`, which may ask the user to sign in. */
export function googleCalendar(getToken: () => Promise<string>, request: typeof fetch = fetch): CalendarProvider {
  async function getAll<T>(path: string, params: Record<string, string>): Promise<T[]> {
    const headers = { Authorization: `Bearer ${await getToken()}` };
    const items: T[] = [];
    let pageToken: string | undefined;
    do {
      const query = new URLSearchParams({ ...params, ...(pageToken && { pageToken }) });
      const response = await request(`${API}/${path}?${query}`, { headers });
      const body = await response.json().catch(() => ({}));
      if (response.status === 401) throw new GoogleSignInRequired();
      if (!response.ok) throw new Error(`Google Calendar: ${body.error?.message ?? `error ${response.status}`}`);
      items.push(...(body.items ?? []));
      pageToken = body.nextPageToken;
    } while (pageToken);
    return items;
  }

  return {
    async listCalendars() {
      const calendars = await getAll<GoogleCalendar>("users/me/calendarList", { minAccessRole: "reader" });
      return calendars.flatMap(({ id, summary, summaryOverride, timeZone }) =>
        id ? [{ id, label: summaryOverride || summary || id, timezone: timeZone ?? "" }] : [],
      );
    },
    async fetchEvents(calendarId, start, end, timezone) {
      const events = await getAll<GoogleEvent>(`calendars/${encodeURIComponent(calendarId)}/events`, {
        timeMin: midnight(start, timezone),
        timeMax: midnight(addDays(end, 1), timezone),
        // Google then reports times in this timezone, which decides the billing day.
        timeZone: timezone,
        singleEvents: "true",
        orderBy: "startTime",
        maxResults: "2500",
      });
      return events.flatMap((item) => toEvent(calendarId, timezone, item));
    },
  };
}
