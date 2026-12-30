/** Calendar-day helpers. Days are ISO strings (YYYY-MM-DD), so they compare correctly as text. */

const DAY_MS = 86_400_000;

export function utcNow(): string {
  return new Date().toISOString().replace(/\.\d{3}Z$/, "Z");
}

export function today(): string {
  const now = new Date();
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

export function addDays(day: string, count: number): string {
  return new Date(Date.parse(`${day}T00:00:00Z`) + count * DAY_MS).toISOString().slice(0, 10);
}

export function endOfMonth(day: string): string {
  const [year, month] = day.split("-").map(Number) as [number, number];
  return new Date(Date.UTC(year, month, 0)).toISOString().slice(0, 10);
}

/** The full calendar month before the given day. */
export function previousMonth(day: string): { start: string; end: string } {
  const end = addDays(`${day.slice(0, 7)}-01`, -1);
  return { start: `${end.slice(0, 7)}-01`, end };
}

export function isDay(value: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const time = Date.parse(`${value}T00:00:00Z`);
  return !Number.isNaN(time) && new Date(time).toISOString().startsWith(value);
}

export function isTimezone(value: string): boolean {
  try {
    new Intl.DateTimeFormat("en", { timeZone: value });
    return true;
  } catch {
    return false;
  }
}

function offsetMinutes(instant: number, timezone: string): number {
  const parts = new Intl.DateTimeFormat("en-US", {
    timeZone: timezone,
    hourCycle: "h23",
    year: "numeric",
    month: "numeric",
    day: "numeric",
    hour: "numeric",
    minute: "numeric",
  }).formatToParts(instant);
  const get = (type: string) => Number(parts.find((part) => part.type === type)?.value);
  const wall = Date.UTC(get("year"), get("month") - 1, get("day"), get("hour"), get("minute"));
  return Math.round((wall - instant) / 60_000);
}

/** Midnight at the start of a day in a timezone, as an ISO string with its UTC offset. */
export function midnight(day: string, timezone: string): string {
  const wall = Date.parse(`${day}T00:00:00Z`);
  // The offset depends on the instant, so correct the first guess once for days near a DST change.
  const guess = offsetMinutes(wall, timezone);
  const offset = offsetMinutes(wall - guess * 60_000, timezone);
  const size = Math.abs(offset);
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${day}T00:00:00${offset < 0 ? "-" : "+"}${pad(Math.floor(size / 60))}:${pad(size % 60)}`;
}
