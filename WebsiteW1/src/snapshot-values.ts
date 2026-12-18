// Values are normalized ID -> nonnegative counter observations, not game catalog names.
export function validCounter(value: unknown): value is string | number {
  return typeof value === "string" ? /^(0|[1-9][0-9]{0,29})$/.test(value) :
    typeof value === "number" && Number.isSafeInteger(value) && value >= 0 && value <= 2147483647;
}
export function validSnapshotItems(value: unknown): value is Record<string,string | number> {
  if (!value || Array.isArray(value) || typeof value !== "object") return false;
  const entries = Object.entries(value);
  return entries.length <= 128 && entries.every(([id,count]) =>
    /^[1-9]\d{0,5}$/.test(id) && validCounter(count));
}
