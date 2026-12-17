/** Manual planner. No inventory/telemetry reads and no side effects. */
export type BondGroup = { from: number; to: number; bees: number; progress: number };
export type BondProblem = "table" | "groups" | "level" | "count" | "progress" | "bonus" | "inventory";
export type BondPlan =
  | { ok: false; reason: BondProblem; row?: number }
  | { ok: true; bond: bigint; treats: bigint; buy: bigint; rows: { bond: bigint; treats: bigint }[] };
const integer = Number.isSafeInteger;
export const supportedBondLevels = 22;

// Use only KARTA's verified W0 range. Unknown thresholds are never extrapolated.
export function planBond(cumulative: readonly number[], groups: readonly BondGroup[], bonus: string, owned: number): BondPlan {
  const levels = cumulative.slice(0, supportedBondLevels);
  if (levels.length < 2 || levels[0] !== 0 || !levels.every((v, i) => integer(v) && (!i || v > levels[i - 1])))
    return { ok: false, reason: "table" };
  if (!groups.length || groups.length > 50) return { ok: false, reason: "groups" };
  if (!integer(owned) || owned < 0) return { ok: false, reason: "inventory" };
  // Two decimal places of bonus, parsed as integer basis points, not a float.
  const pct = /^(\d{1,4})(?:[.,](\d{1,2}))?$/.exec(bonus.trim());
  if (!pct) return { ok: false, reason: "bonus" };
  const bps = Number(pct[1]) * 100 + Number((pct[2] || "").padEnd(2, "0"));
  if (bps > 100000) return { ok: false, reason: "bonus" }; // Input guard, not a game cap.
  const denominator = 10n * (10000n + BigInt(bps));
  let bees = 0, bond = 0n, treats = 0n;
  const rows: { bond: bigint; treats: bigint }[] = [];
  for (const [row, g] of groups.entries()) {
    if (!integer(g.from) || !integer(g.to) || g.from < 1 || g.to < g.from || g.to > levels.length)
      return { ok: false, reason: "level", row };
    if (!integer(g.bees) || g.bees < 1 || g.bees > 50 || (bees += g.bees) > 50)
      return { ok: false, reason: "count", row };
    const next = g.from < levels.length ? levels[g.from] - levels[g.from - 1] : null;
    if (!integer(g.progress) || g.progress < 0 || (next === null ? g.progress !== 0 : g.progress >= next))
      return { ok: false, reason: "progress", row };
    const remaining = BigInt(Math.max(0, levels[g.to - 1] - levels[g.from - 1] - g.progress));
    const perBee = (remaining * 10000n + denominator - 1n) / denominator;
    const demand = { bond: remaining * BigInt(g.bees), treats: perBee * BigInt(g.bees) };
    rows.push(demand);
    bond += demand.bond;
    treats += demand.treats;
  }
  return { ok: true, bond, treats, buy: treats > BigInt(owned) ? treats - BigInt(owned) : 0n, rows };
}
