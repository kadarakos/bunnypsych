/**
 * Title patterns: literal text plus exactly one placeholder for the client.
 *
 * `Session with (nickname).` matches that title and captures the nickname. Everything outside the
 * placeholder is literal, so a pattern can never become an arbitrary regular expression.
 */

const PLACEHOLDER = /\((nickname|name|client)\)/;
const EDGE_PUNCTUATION = new Set(" \t\r\n.,;:!?()[]{}<>\"'`-–—|/\\");

export class PatternError extends Error {}

export function normalizeTitle(text: string): string {
  return text.normalize("NFKC").replace(/\s+/g, " ").trim();
}

/** Comparison key for names: case, whitespace and surrounding punctuation do not matter. */
export function normalizeName(value: string): string {
  // Upper-casing first folds letters such as "ß" to "ss".
  const text = [...normalizeTitle(value).toUpperCase().toLowerCase()];
  let start = 0;
  let end = text.length;
  while (start < end && EDGE_PUNCTUATION.has(text[start]!)) start++;
  while (end > start && EDGE_PUNCTUATION.has(text[end - 1]!)) end--;
  return text.slice(start, end).join("");
}

function literal(text: string): string {
  return text.replace(/[.*+?^${}()|[\]\\/]/g, "\\$&").replace(/ /g, "\\s+");
}

export function compilePattern(pattern: string): RegExp {
  const cleaned = normalizeTitle(pattern);
  if (!cleaned) throw new PatternError("A pattern cannot be empty.");
  // Splitting on a capturing group alternates literal text and placeholder names.
  const parts = cleaned.split(PLACEHOLDER);
  if (parts.length === 1) {
    throw new PatternError("A pattern must contain exactly one placeholder, for example (nickname).");
  }
  if (parts.length > 3) {
    throw new PatternError("A pattern can contain only one placeholder. Everything else must be literal text.");
  }
  return new RegExp(`^${literal(parts[0]!)}(.+?)${literal(parts[2]!)}$`, "iu");
}

/** Return the nickname captured by the first matching pattern, or null when none matches. */
export function matchTitle(patterns: string[], title: string): { pattern: string; nickname: string } | null {
  const normalized = normalizeTitle(title);
  for (const pattern of patterns) {
    const nickname = compilePattern(pattern).exec(normalized)?.[1]?.trim();
    if (nickname) return { pattern, nickname };
  }
  return null;
}
