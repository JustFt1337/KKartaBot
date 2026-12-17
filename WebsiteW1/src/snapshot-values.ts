// Values are normalized ID -> nonnegative counter observations, not game catalog names.
export function validSnapshotItems(value: unknown): value is Record<string,number> {
  if (!value || Array.isArray(value) || typeof value !== "object") return false;
  const entries = Object.entries(value);
  return entries.length <= 128 && entries.every(([id,count]) =>
    /^[1-9]\d{0,5}$/.test(id) && typeof count === "number" && Number.isSafeInteger(count) &&
    count >= 0 && count <= 2147483647);
}
