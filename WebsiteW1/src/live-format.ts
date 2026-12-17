/// <reference lib="es2023.intl" />
// Decimal strings are authoritative; never coerce large balances through Number.
export function amount(value: unknown, locale: string) {
  if (typeof value !== "string" || value.length > 100 ||
      !/^-?\d+(?:\.\d+)?(?:E[+-]?\d{1,2})?$/i.test(value)) return "—";
  if (/^-?\d+$/.test(value)) return BigInt(value).toLocaleString(locale);
  // Current ECMA-402 engines accept a numeric string without binary rounding.
  return new Intl.NumberFormat(locale, { maximumFractionDigits: 2 }).format(value as `${number}`);
}
