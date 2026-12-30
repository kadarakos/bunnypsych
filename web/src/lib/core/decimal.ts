/** Exact decimal arithmetic for money. Values are non-negative decimal strings such as "60.00". */

const DECIMAL = /^(\d+)(?:\.(\d+))?$/;

interface Scaled {
  units: bigint;
  scale: bigint;
}

function parse(value: string): Scaled {
  const match = DECIMAL.exec(value);
  if (!match) throw new Error(`Not a valid amount: ${value}`);
  const fraction = match[2] ?? "";
  return { units: BigInt(match[1] + fraction), scale: 10n ** BigInt(fraction.length) };
}

function divideHalfUp(numerator: bigint, denominator: bigint): bigint {
  return (2n * numerator + denominator) / (2n * denominator);
}

function formatCents(cents: bigint): string {
  const digits = cents.toString().padStart(3, "0");
  return `${digits.slice(0, -2)}.${digits.slice(-2)}`;
}

export function isDecimal(value: string): boolean {
  return DECIMAL.test(value);
}

/** Round to two decimal places, half up. */
export function money(value: string): string {
  return multiply(value, "1");
}

export function multiply(a: string, b: string): string {
  const [x, y] = [parse(a), parse(b)];
  return formatCents(divideHalfUp(x.units * y.units * 100n, x.scale * y.scale));
}

export function add(...values: string[]): string {
  return formatCents(values.reduce((sum, value) => sum + parse(money(value)).units, 0n));
}

export function percentOf(amount: string, percent: string): string {
  const [x, y] = [parse(amount), parse(percent)];
  return formatCents(divideHalfUp(x.units * y.units, x.scale * y.scale));
}

export function isZero(value: string): boolean {
  return parse(value).units === 0n;
}

/** Drop trailing zeros: "19.00" becomes "19". */
export function compact(value: string): string {
  return value.includes(".") ? value.replace(/\.?0+$/, "") : value;
}
