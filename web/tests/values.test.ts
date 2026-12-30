import { describe, expect, test } from "vitest";
import { addDays, endOfMonth, isDay, midnight, previousMonth } from "../src/lib/core/dates";
import { add, compact, isZero, money, multiply, percentOf } from "../src/lib/core/decimal";

describe("decimal", () => {
  test("rounds half up without floating point error", () => {
    expect(money("1.005")).toBe("1.01");
    expect(money("1.004")).toBe("1.00");
    expect(money("60")).toBe("60.00");
    expect(money("0.05")).toBe("0.05");
  });
  test("adds, multiplies and takes percentages exactly", () => {
    expect(add("0.10", "0.20")).toBe("0.30");
    expect(add()).toBe("0.00");
    expect(multiply("1.5", "72.55")).toBe("108.83");
    expect(percentOf("120.00", "27")).toBe("32.40");
    expect(percentOf("145.00", "19.5")).toBe("28.28");
  });
  test("recognises zero and trims trailing zeros", () => {
    expect(isZero("0.00")).toBe(true);
    expect(isZero("0.01")).toBe(false);
    expect([compact("19.00"), compact("7.50"), compact("100")]).toEqual(["19", "7.5", "100"]);
  });
  test.each(["", "-1", "1,5", "1e3", "abc", "."])("rejects %j", (value) => {
    expect(() => money(value)).toThrow("Not a valid amount");
  });
});

describe("dates", () => {
  test("handles month ends and leap years", () => {
    expect(endOfMonth("2026-02-10")).toBe("2026-02-28");
    expect(endOfMonth("2028-02-10")).toBe("2028-02-29");
    expect(addDays("2026-12-31", 7)).toBe("2027-01-07");
    expect(previousMonth("2026-01-15")).toEqual({ start: "2025-12-01", end: "2025-12-31" });
  });
  test("rejects impossible days", () => {
    expect([isDay("2026-02-30"), isDay("2026-2-3"), isDay("2026-02-28")]).toEqual([false, false, true]);
  });
  test("finds midnight around daylight saving changes", () => {
    expect(midnight("2026-07-01", "Europe/Budapest")).toBe("2026-07-01T00:00:00+02:00");
    expect(midnight("2026-03-29", "Europe/Budapest")).toBe("2026-03-29T00:00:00+01:00");
    expect(midnight("2026-03-30", "Europe/Budapest")).toBe("2026-03-30T00:00:00+02:00");
    expect(midnight("2026-10-25", "Europe/Budapest")).toBe("2026-10-25T00:00:00+02:00");
    expect(midnight("2026-01-01", "America/New_York")).toBe("2026-01-01T00:00:00-05:00");
    expect(midnight("2026-01-01", "Asia/Kolkata")).toBe("2026-01-01T00:00:00+05:30");
  });
});
