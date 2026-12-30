/** A demo calendar with made-up sessions, for trying the app without a Google account. */

import demo from "../../../../data/mock_calendar.json";
import type { CalendarProvider } from "../core/calendar";

export const mockCalendar: CalendarProvider = {
  async listCalendars() {
    return [{ id: demo.calendar_id, label: demo.label, timezone: demo.timezone }];
  },
  async fetchEvents(_calendarId, start, end) {
    return demo.events
      .filter((event) => event.start.slice(0, 10) >= start && event.start.slice(0, 10) <= end)
      .map((event) => ({
        ...event,
        event_id: `mock:${event.start}:${event.title}`,
        all_day: false,
        cancelled: false,
        etag: null,
        recurring_event_id: null,
      }));
  },
};
