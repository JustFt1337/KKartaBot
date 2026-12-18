/// <reference lib="es2023.intl" />
// Decimal strings are authoritative; never coerce large balances through Number.
export function amount(value: unknown, locale: string) {
  if (typeof value !== "string" || value.length > 100 ||
      !/^-?\d+(?:\.\d+)?(?:E[+-]?\d{1,2})?$/i.test(value)) return "—";
  if (/^-?\d+$/.test(value)) return BigInt(value).toLocaleString(locale);
  // Current ECMA-402 engines accept a numeric string without binary rounding.
  return new Intl.NumberFormat(locale, { maximumFractionDigits: 2 }).format(value as `${number}`);
}

export function exactDecimal(value: string, locale: string) {
  const match = /^(-?)(\d+)(?:\.(\d+))?$/.exec(value);
  if (!match || value.length > 100) return amount(value, locale);
  const decimal = new Intl.NumberFormat(locale).formatToParts(1.1).find(p => p.type === "decimal")?.value;
  return match[1] + BigInt(match[2]).toLocaleString(locale) + (match[3] ? (decimal || ".") + match[3] : "");
}

export function compactDecimal(value: string, locale: string) {
  const m = /^(-?)(\d+)(?:\.(\d+))?$/.exec(value);
  if (!m || m[2].length < 4 || value.length > 100) return amount(value, locale);
  const suffix = ["", "K", "M", "B", "T", "Qa", "Qi", "Sx", "Sp", "Oc", "No", "Dc", "Ud"];
  const fraction = m[3] || "";
  const n = BigInt(m[2] + fraction);
  let group = Math.floor((m[2].length - 1) / 3);
  const scaled = () => {
    const unit = 10n ** BigInt(3 * group + fraction.length);
    return (100n * n + unit / 2n) / unit;
  };
  if (scaled() >= 100000n) group++;
  if (!suffix[group]) return exactDecimal(value, locale);
  return m[1] + (Number(scaled()) / 100).toLocaleString(locale) + " " + suffix[group];
}
