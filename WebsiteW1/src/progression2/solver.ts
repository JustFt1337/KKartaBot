import type { Plan, Account, Condition, Result } from "./model";
const amount = (v: unknown) =>
  typeof v === "string" && /^(0|[1-9]\d{0,79})$/.test(v) ? BigInt(v) : null;
const own = <T>(d: Record<string, T>, k: string) =>
  Object.prototype.hasOwnProperty.call(d, k) ? d[k] : undefined;
const refs = (c?: Condition): string[] =>
  !c
    ? []
    : "goal" in c
      ? [c.goal]
      : "all" in c
        ? c.all.flatMap(refs)
        : "any" in c
          ? c.any.flatMap(refs)
          : [];
export function solve(plan: Plan, a: Account): Record<string, Result> {
  const out: Record<string, Result> = Object.create(null),
    goals = new Map(plan.goals.map((g) => [g.id, g])),
    completed = new Set(a.completed),
    cycle = new Set<string>();
  // Bounded plan: check membership per origin, including cycles reached by a cross edge.
  const edges = new Map(
    plan.goals.map((g) => [
      g.id,
      [...refs(g.depends), ...refs(g.achieved), ...(g.supersededBy ?? [])],
    ]),
  );
  for (const id of goals.keys()) {
    const stack = [...(edges.get(id) ?? [])],
      seen = new Set<string>();
    while (stack.length) {
      const next = stack.pop()!;
      if (next === id) {
        cycle.add(id);
        break;
      }
      if (seen.has(next)) continue;
      seen.add(next);
      stack.push(...(edges.get(next) ?? []));
    }
  }
  type Tri = true | false | null;
  function test(c: Condition): Tri {
    if ("all" in c || "any" in c) {
      const all = "all" in c,
        rs = (all ? c.all : c.any).map(test);
      return rs.includes(!all) ? !all : rs.includes(null) ? null : all;
    }
    if ("goal" in c) {
      if (!goals.has(c.goal) || cycle.has(c.goal)) return null;
      return reached(c.goal);
    }
    if ("fact" in c) {
      const v = own(a.facts, c.fact);
      return v == null ? null : v === c.equals;
    }
    const v = amount(own(a.stock, c.stock)),
      n = amount(c.atLeast);
    return v === null || n === null ? null : v >= n;
  }
  const memory = new Map<string, Tri>();
  function reached(id: string): Tri {
    if (completed.has(id)) return true;
    if (memory.has(id)) return memory.get(id)!;
    const g = goals.get(id);
    if (!g || cycle.has(id)) return null;
    const evidence: Tri[] = [
      g.achieved ? test(g.achieved) : false,
      ...(g.supersededBy ?? []).map(reached),
    ];
    const result = evidence.includes(true)
      ? true
      : evidence.includes(null)
        ? null
        : false;
    memory.set(id, result);
    return result;
  }
  const used = new Map<string, bigint>(),
    reserved = new Map<string, bigint>();
  for (const [id, rows] of Object.entries(plan.allocations ?? {}))
    if (goals.has(id) && !reached(id))
      for (const [k, v] of Object.entries(rows)) {
        const n = amount(v);
        if (n !== null) reserved.set(k, (reserved.get(k) ?? 0n) + n);
      }
  for (const g of [...plan.goals].sort(
    (x, y) =>
      y.priority - x.priority ||
      Number(!!x.optional) - Number(!!y.optional) ||
      (x.id < y.id ? -1 : x.id > y.id ? 1 : 0),
  )) {
    const put = (status: Result["status"], reason: string) =>
      (out[g.id] = { status, reason });
    if (cycle.has(g.id)) {
      put("cycle", "Dependency cycle");
      continue;
    }
    if (completed.has(g.id) || (g.achieved && test(g.achieved) === true)) {
      put("done", "Confirmed goal");
      continue;
    }
    if (reached(g.id)) {
      put("skipped", "A later stage is confirmed");
      continue;
    }
    const d = g.depends ? test(g.depends) : true;
    if (d !== true) {
      put(
        d === null ? "unknown" : "blocked",
        "Prerequisite: " + JSON.stringify(g.depends),
      );
      continue;
    }
    const spends: [string, bigint, bigint][] = [];
    let failure: Result | undefined;
    for (const [k, v] of Object.entries(g.cost ?? {})) {
      const n = amount(v),
        s = amount(own(a.stock, k)),
        floor = amount(own(a.reserve, k) ?? "0"),
        earmark = amount(
          own(own(plan.allocations ?? {}, g.id) ?? {}, k) ?? "0",
        );
      if (n === 0n) continue;
      if (n === null || s === null || floor === null || earmark === null) {
        failure = { status: "unknown", reason: k + ": quantity unknown" };
        break;
      }
      const holds = reserved.get(k) ?? 0n,
        spent = used.get(k) ?? 0n;
      if (s < n || s - floor < n) {
        failure = {
          status: "blocked",
          reason: k + ": shortage or reserve floor",
        };
        break;
      }
      if (s - floor - spent - holds + earmark < n) {
        failure = {
          status: "conflict",
          reason: k + ": claimed by another goal",
        };
        break;
      }
      spends.push([k, n, earmark]);
    }
    if (failure) {
      out[g.id] = failure;
      continue;
    }
    for (const [k, n, e] of spends) {
      used.set(k, (used.get(k) ?? 0n) + n);
      reserved.set(k, (reserved.get(k) ?? 0n) - (n < e ? n : e));
    }
    put("ready", "Prerequisites met; resources allocated in simulation");
  }
  return out;
}
