import { describe, expect, test } from "vitest";
import { ingestAppointments, previewEvents, type CalendarEvent } from "../src/lib/core/calendar";
import { linkAppointment } from "../src/lib/core/matching";
import { CalendarLayer, CalendarSettings } from "../src/lib/core/models";
import { mockCalendar } from "../src/lib/platform/mockCalendar";
import { appointment, client, count, vault } from "./helpers";

const event = (title: string, values: Partial<CalendarEvent> = {}): CalendarEvent => ({
  event_id: `event-${title}`,
  title,
  start: "2026-10-25T09:00:00+01:00",
  end: null,
  all_day: false,
  cancelled: false,
  etag: null,
  recurring_event_id: null,
  ...values,
});

const preview = (events: CalendarEvent[], patterns = ["Session with (nickname)."], settings: object = {}) =>
  previewEvents(
    events,
    CalendarLayer.parse({ provider: "mock", calendar_id: "demo", label: "Demo", patterns }),
    CalendarSettings.parse(settings),
  );

describe("preview", () => {
  test("keeps matching events and counts the rest as skipped", () => {
    const result = preview([event("Session with Anna."), event("Team meeting"), event("")]);
    expect(result).toMatchObject({ fetched: 3, skipped: 2 });
    expect(result.appointments.map((item) => item.nickname)).toEqual(["Anna"]);
  });
  test("skips cancelled events, and all-day events when asked to", () => {
    expect(preview([event("Session with Anna.", { cancelled: true })]).skipped).toBe(1);
    expect(preview([event("Session with Anna.", { all_day: true })]).skipped).toBe(0);
    expect(preview([event("Session with Anna.", { all_day: true })], undefined, { ignore_all_day: true }).skipped).toBe(1);
  });
  test("keeps ignored titles as ignored", () => {
    const [item] = preview([event("Block")], ["(nickname)"], { ignore_titles: "^block$" }).appointments;
    expect(item).toMatchObject({ status: "ignored", link_source: "ignored" });
  });
  test("uses the whole title without patterns, and sorts by start", () => {
    const later = event("Béla", { start: "2026-10-25T15:00:00+01:00" });
    expect(preview([later, event("Anna")], []).appointments.map((item) => item.nickname)).toEqual(["Anna", "Béla"]);
  });
  test("reads the demo calendar", async () => {
    const events = await mockCalendar.fetchEvents("mock-demo", "2026-09-01", "2026-10-31", "Europe/Budapest");
    const result = preview(events, ["(nickname)"], { ignore_titles: "^(block|hold)$" });
    expect(result.appointments).toHaveLength(19);
    expect(count(result.appointments, (item) => item.status === "ignored")).toBe(2);
  });
});

describe("ingest", () => {
  const anna = client({ display_name: "Kovács Anna", aliases: ["Anna"] });

  test("matches new sessions and updates instead of duplicating", () => {
    const data = vault({ clients: [anna] });
    const incoming = [
      appointment("Anna"),
      appointment("Block", { status: "ignored", link_source: "ignored" }),
      appointment("Unknown"),
    ];
    expect(ingestAppointments(data, incoming)).toEqual({ added: 3, updated: 0, invoiced: 0 });
    expect(data.appointments.map((item) => item.status)).toEqual(["matched", "ignored", "unmatched"]);
    expect(ingestAppointments(data, incoming)).toEqual({ added: 0, updated: 3, invoiced: 0 });
    expect(data.appointments).toHaveLength(3);
  });

  test("keeps a manual link when the title changes", () => {
    const data = vault({ clients: [anna], appointments: [appointment("Someone", { event_id: "a" })] });
    linkAppointment(data.appointments[0]!, data.clients[0]!);
    ingestAppointments(data, [appointment("Block", { event_id: "a", status: "ignored", link_source: "ignored" })]);
    expect(data.appointments[0]).toMatchObject({ raw_title: "Block", client_id: anna.id, link_source: "manual" });
  });

  test("never changes an invoiced session", () => {
    const invoiced = appointment("Anna", { event_id: "a", status: "matched", client_id: anna.id, invoice_id: "inv_1" });
    const data = vault({ clients: [anna], appointments: [invoiced] });
    expect(ingestAppointments(data, [appointment("Other", { event_id: "a" })]).invoiced).toBe(1);
    expect(data.appointments[0]!.raw_title).toBe("Anna");
  });
});
