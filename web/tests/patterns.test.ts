import { expect, test } from "vitest";
import { compilePattern, matchTitle, normalizeName, normalizeTitle } from "../src/lib/core/patterns";

const nickname = (pattern: string, title: string) => matchTitle([pattern], title)?.nickname ?? null;

test.each([
  ["Session with (nickname).", "Session with Anna.", "Anna"],
  ["Session with (nickname).", "  session   WITH   Nagy Béla.  ", "Nagy Béla"],
  ["Session with (nickname).", "Session with   Réka  .", "Réka"],
  ["Session with (nickname).", "Session with Anna. (moved)", null],
  ["[therapy] (nickname)?", "[therapy] Anna?", "Anna"],
  ["[therapy] (nickname)?", "[therapy] Anna", null],
  ["(nickname)", "Réka (online)", "Réka (online)"],
  ["Session with (client).", "Session with Anna.", "Anna"],
  ["(name) (online)", "Anna (online)", "Anna"],
  ["(nickname) (online)", "Anna", null],
  ["(nickname) - 50/50", "Anna - 50/50", "Anna"],
])("%s on %s", (pattern, title, expected) => {
  expect(nickname(pattern, title)).toBe(expected);
});

test("the first matching pattern wins", () => {
  expect(matchTitle(["Session with (nickname).", "(nickname)"], "Session with Anna.")).toEqual({
    pattern: "Session with (nickname).",
    nickname: "Anna",
  });
});

test.each([
  ["(nickname) and (client)", "only one placeholder"],
  ["Session with (type).", "exactly one placeholder"],
  ["Session with Anna", "exactly one placeholder"],
  ["   ", "cannot be empty"],
])("rejects %j", (pattern, message) => {
  expect(() => compilePattern(pattern)).toThrow(message);
});

test.each([
  ["  Anna   Kovács ", "anna kovács"],
  ["KOVÁCS Anna", "kovács anna"],
  ["Ａｎｎａ", "anna"],
  ["(Anna)", "anna"],
  ["O'Brien", "o'brien"],
  ["Strauß", "strauss"],
  ["", ""],
])("normalizes the name %j", (raw, expected) => {
  expect(normalizeName(raw)).toBe(expected);
});

test("normalizes unicode whitespace in titles", () => {
  expect(normalizeTitle("  Anna\u00a0\u2003Béla  ")).toBe("Anna Béla");
});
