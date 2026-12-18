import { decodeManualHive } from "../hiveCodec";
import type { HiveCell } from "../hiveDraft";
export type HiveDetails = Record<string, unknown>;
export function snapshot(raw: unknown): HiveCell[] | null {
  if (typeof raw !== "string") return null;
  const result = decodeManualHive(raw);
  return result.ok ? result.cells : null;
}
export function assessHive(d: HiveDetails, current: HiveCell[] | null) {
  const target = snapshot(d.target);
  if (!current || !target)
    return { state: "unknown", matched: 0, total: target?.length ?? 0 };
  const locks = Array.isArray(d.locked) ? d.locked : [],
    minLevel = Number(d.floor) || 1;
  const compatible = (t: HiveCell, c: HiveCell) =>
    (t.type === c.type || (t.type === d.swapFrom && c.type === d.swapTo)) &&
    c.level >= Math.max(minLevel, t.level) &&
    (!t.gift || c.gift);
  const fixed = new Set<number>();
  for (const i of locks) {
    if (
      !Number.isInteger(i) ||
      i < 0 ||
      i >= 50 ||
      !compatible(target[i], current[i]) ||
      target[i].type !== current[i].type
    )
      return { state: "protected", matched: 0, total: 50 };
    fixed.add(i);
  }
  const assigned = new Map<number, number>();
  function fit(i: number, seen: Set<number>): boolean {
    for (let j = 0; j < current!.length; j++) {
      if (fixed.has(j) || seen.has(j) || !compatible(target![i], current![j]))
        continue;
      seen.add(j);
      const prev = assigned.get(j);
      if (prev === undefined || fit(prev, seen)) {
        assigned.set(j, i);
        return true;
      }
    }
    return false;
  }
  target.forEach((_, i) => {
    if (!fixed.has(i)) fit(i, new Set());
  });
  const matched = assigned.size + fixed.size;
  const tolerance = Number(d.tolerance) || 0;
  return {
    state:
      matched >= 50 - Math.max(0, Math.min(49, tolerance)) ? "met" : "short",
    matched,
    total: 50,
  };
}
