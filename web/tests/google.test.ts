import { expect, test, vi } from "vitest";
import { googleCalendar, GoogleSignInRequired } from "../src/lib/platform/google";

const respond = (...bodies: unknown[]) => {
  const request = vi.fn<typeof fetch>();
  for (const body of bodies) request.mockResolvedValueOnce(Response.json(body));
  return request;
};
const url = (request: ReturnType<typeof respond>, call: number) => new URL(String(request.mock.calls[call]![0]));

test("lists calendars across pages with a bearer token", async () => {
  const request = respond(
    { items: [{ id: "a@example.com", summary: "Work", timeZone: "Europe/Berlin" }], nextPageToken: "next" },
    { items: [{ id: "b", summary: "B", summaryOverride: "Private" }, { summary: "no id" }] },
  );
  expect(await googleCalendar(async () => "token", request).listCalendars()).toEqual([
    { id: "a@example.com", label: "Work", timezone: "Europe/Berlin" },
    { id: "b", label: "Private", timezone: "" },
  ]);
  expect(url(request, 1).searchParams.get("pageToken")).toBe("next");
  expect(request.mock.calls[0]![1]!.headers).toEqual({ Authorization: "Bearer token" });
});

test("fetches whole days in the calendar's timezone", async () => {
  const request = respond({
    items: [
      {
        id: "1",
        summary: "Session with Anna.",
        start: { dateTime: "2026-09-02T09:00:00+02:00" },
        end: { dateTime: "2026-09-02T09:50:00+02:00" },
        etag: "e",
        recurringEventId: "series",
      },
      { id: "2", start: { date: "2026-09-03" }, end: { date: "2026-09-04" } },
      { id: "3", summary: "Gone", status: "cancelled" },
    ],
  });
  const events = await googleCalendar(async () => "token", request).fetchEvents(
    "a/b@example.com",
    "2026-09-01",
    "2026-09-30",
    "Europe/Budapest",
  );
  const query = url(request, 0);
  expect(query.pathname).toBe("/calendar/v3/calendars/a%2Fb%40example.com/events");
  expect(Object.fromEntries(query.searchParams)).toMatchObject({
    timeMin: "2026-09-01T00:00:00+02:00",
    timeMax: "2026-10-01T00:00:00+02:00",
    timeZone: "Europe/Budapest",
    singleEvents: "true",
  });
  expect(events).toMatchObject([
    { event_id: "google:a/b@example.com:1", title: "Session with Anna.", all_day: false, recurring_event_id: "series" },
    { title: "", all_day: true, start: "2026-09-03T00:00:00+02:00", end: "2026-09-04T00:00:00+02:00" },
  ]);
});

test("reports expired logins and Google's own error messages", async () => {
  const failing = (status: number) =>
    vi.fn<typeof fetch>().mockResolvedValue(Response.json({ error: { message: "API not enabled" } }, { status }));
  await expect(googleCalendar(async () => "t", failing(401)).listCalendars()).rejects.toThrow(GoogleSignInRequired);
  await expect(googleCalendar(async () => "t", failing(403)).listCalendars()).rejects.toThrow("API not enabled");
});
