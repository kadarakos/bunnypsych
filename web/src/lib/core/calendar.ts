/** Turn calendar events into sessions, and merge them into the vault. */

import { utcNow } from "./dates";
import { ignoreAppointment, resolveAppointment } from "./matching";
import { Appointment, type CalendarLayer, type CalendarSettings, type VaultData } from "./models";
import { matchTitle, normalizeTitle } from "./patterns";

export interface CalendarEvent {
  event_id: string;
  title: string;
  start: string;
  end: string | null;
  all_day: boolean;
  cancelled: boolean;
  etag: string | null;
  recurring_event_id: string | null;
}

export interface CalendarInfo {
  id: string;
  label: string;
  timezone: string;
}

/** A read-only source of calendars and events. */
export interface CalendarProvider {
  listCalendars(): Promise<CalendarInfo[]>;
  /** Fetch events from `start` to `end`, both included, with times in the given timezone. */
  fetchEvents(calendarId: string, start: string, end: string, timezone: string): Promise<CalendarEvent[]>;
}

export interface SyncPreview {
  appointments: Appointment[];
  fetched: number;
  skipped: number;
}

/**
 * Apply a layer's patterns to its events. Without patterns, the whole title is the nickname.
 * Titles caught by the ignore rule are kept as ignored so the user can see them.
 */
export function previewEvents(
  events: CalendarEvent[],
  layer: CalendarLayer,
  settings: CalendarSettings,
): SyncPreview {
  const ignore = settings.ignore_titles ? new RegExp(settings.ignore_titles, "iu") : null;
  const appointments = events.flatMap((event) => {
    if (event.cancelled || (settings.ignore_all_day && event.all_day)) return [];
    const nickname = layer.patterns.length
      ? matchTitle(layer.patterns, event.title)?.nickname
      : normalizeTitle(event.title);
    if (!nickname) return [];
    const ignored = ignore?.test(nickname) ?? false;
    return Appointment.parse({
      calendar_id: layer.calendar_id,
      event_id: event.event_id,
      recurring_event_id: event.recurring_event_id,
      nickname: nickname.slice(0, 200),
      raw_title: event.title,
      start: event.start,
      end: event.end && Date.parse(event.end) > Date.parse(event.start) ? event.end : null,
      status: ignored ? "ignored" : "unmatched",
      link_source: ignored ? "ignored" : "auto",
      etag: event.etag,
    });
  });
  appointments.sort((a, b) => Date.parse(a.start) - Date.parse(b.start));
  return { appointments, fetched: events.length, skipped: events.length - appointments.length };
}

export interface IngestSummary {
  added: number;
  updated: number;
  invoiced: number;
}

/** Merge sessions by event id. Manual decisions are kept and invoiced sessions never change. */
export function ingestAppointments(data: VaultData, incoming: Appointment[]): IngestSummary {
  const existing = new Map(data.appointments.map((item) => [item.event_id, item]));
  const summary: IngestSummary = { added: 0, updated: 0, invoiced: 0 };

  for (const item of incoming) {
    const current = existing.get(item.event_id);
    if (!current) {
      const added = structuredClone(item);
      resolveAppointment(added, data.clients);
      data.appointments.push(added);
      existing.set(added.event_id, added);
      summary.added++;
    } else if (current.invoice_id !== null) {
      summary.invoiced++;
    } else {
      const { raw_title, nickname, start, end } = item;
      Object.assign(current, { raw_title, nickname, start, end, updated_at: utcNow() });
      if (current.link_source === "auto" && item.status === "ignored") ignoreAppointment(current);
      else resolveAppointment(current, data.clients);
      summary.updated++;
    }
  }
  return summary;
}
