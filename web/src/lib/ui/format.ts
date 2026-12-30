export function plural(count: number, noun: string): string {
  return `${count} ${noun}${count === 1 ? "" : "s"}`;
}

/** Show a session's time as it is in its own timezone, for example "Wed 2 Sep 2026, 09:00". */
export function sessionTime(start: string): string {
  const day = new Intl.DateTimeFormat("en-GB", {
    weekday: "short",
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  }).format(Date.parse(`${start.slice(0, 10)}T00:00:00Z`));
  return `${day.replace(",", "")}, ${start.slice(11, 16)}`;
}

/** Accept a decimal comma. */
export function amountInput(value: string): string {
  return value.trim().replace(",", ".");
}

export function toLines(value: string): string[] {
  return value.split("\n").map((line) => line.trim()).filter(Boolean);
}
