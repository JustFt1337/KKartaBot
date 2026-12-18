import { openGoals } from "../progressionPlan";
import type { Account, Condition, Goal, Plan, Scalar, Tree } from "./model";

export type StudioState = {
  schema: "kk.progression/2";
  title: string;
  plan: Plan;
  account: Account;
  revision: number;
};
const key = "kk.progression.studio/2",
  limit = 1_200_000;
const trees: readonly Tree[] = [
  "equipment",
  "hive",
  "quest",
  "amulet",
  "resource",
  "custom",
];
const forbidden = new Set(["__proto__", "prototype", "constructor"]);
const record = (v: unknown): v is Record<string, unknown> =>
  !!v && typeof v === "object" && !Array.isArray(v);
const id = (v: unknown): v is string =>
  typeof v === "string" && /^[\w.-]{1,80}$/.test(v) && !forbidden.has(v);
const quantity = (v: unknown): v is string =>
  typeof v === "string" && /^(0|[1-9]\d{0,79})$/.test(v);
const dictKey = (v: string) =>
  !!v && v.length <= 120 && !/[\x00-\x1f\x7f]/.test(v) && !forbidden.has(v);
const text = (v: unknown, n: number): v is string =>
  typeof v === "string" && v.length <= n;
const scalar = (v: unknown): v is Scalar =>
  text(v, 120) ||
  typeof v === "boolean" ||
  (typeof v === "number" && Number.isSafeInteger(v));
const only = (v: Record<string, unknown>, keys: string[]) =>
  Object.keys(v).every((k) => keys.includes(k));
function check(condition: unknown, msg: string): asserts condition {
  if (!condition) throw new Error(msg);
}
function input(s: string): unknown {
  check(
    s.length <= limit && new TextEncoder().encode(s).length <= limit,
    "file too large",
  );
  const source = s.replace(/^\uFEFF/, "");
  const value: unknown = JSON.parse(source);
  const compact = source.replace(/"(?:\\.|[^"\\])*"|[\t\n\r ]+/g, (w) =>
    w[0] === '"' ? w : "",
  );
  // Exports are canonical. Prevent duplicated keys (parse would otherwise silently keep the last).
  check(compact === JSON.stringify(value), "invalid or non-canonical plan");
  return value;
}
function dictionary(
  v: unknown,
  accept: (v: unknown) => boolean,
  max = 256,
): boolean {
  return (
    record(v) &&
    Object.keys(v).length <= max &&
    Object.entries(v).every(([k, x]) => dictKey(k) && accept(x))
  );
}
function detail(v: unknown, depth = 0): boolean {
  if (depth > 8) return false;
  if (
    v === null ||
    text(v, 33000) ||
    typeof v === "boolean" ||
    (typeof v === "number" && Number.isFinite(v))
  )
    return true;
  if (Array.isArray(v))
    return v.length <= 120 && v.every((x) => detail(x, depth + 1));
  return dictionary(v, (x) => detail(x, depth + 1), 64);
}
function state(v: unknown): StudioState {
  check(
    record(v) &&
      only(v, ["schema", "title", "plan", "account", "revision"]) &&
      v.schema === "kk.progression/2" &&
      text(v.title, 96) &&
      typeof v.revision === "number" &&
      Number.isSafeInteger(v.revision) &&
      v.revision >= 0,
    "plan format",
  );
  const p = v.plan,
    a = v.account;
  check(
    record(p) &&
      only(p, ["version", "goals", "allocations"]) &&
      p.version === 2 &&
      Array.isArray(p.goals) &&
      p.goals.length <= 128,
    "goal limit",
  );
  const ids = new Set<string>();
  for (const g of p.goals) {
    check(record(g) && id(g.id) && !ids.has(g.id), "invalid or repeated goal");
    ids.add(g.id);
  }
  let leaves = 0;
  function condition(c: unknown, depth = 0): c is Condition {
    if (!record(c) || depth > 12 || ++leaves > 4096) return false;
    if ("all" in c || "any" in c) {
      const field = "all" in c ? "all" : "any",
        list = c[field];
      return (
        only(c, [field]) &&
        Array.isArray(list) &&
        list.length > 0 &&
        list.length <= 128 &&
        list.every((el) => condition(el, depth + 1))
      );
    }
    if ("goal" in c) return only(c, ["goal"]) && id(c.goal) && ids.has(c.goal);
    if ("fact" in c)
      return (
        only(c, ["fact", "equals"]) &&
        typeof c.fact === "string" &&
        dictKey(c.fact) &&
        scalar(c.equals)
      );
    return (
      only(c, ["stock", "atLeast"]) &&
      typeof c.stock === "string" &&
      dictKey(c.stock) &&
      quantity(c.atLeast)
    );
  }
  for (const g of p.goals) {
    check(
      only(g, [
        "id",
        "tree",
        "title",
        "priority",
        "optional",
        "depends",
        "achieved",
        "supersededBy",
        "cost",
        "catalogId",
        "details",
      ]) &&
        trees.includes(g.tree) &&
        text(g.title, 96) &&
        g.title.trim() &&
        Number.isSafeInteger(g.priority) &&
        Math.abs(g.priority) <= 1000 &&
        (g.optional === undefined || typeof g.optional === "boolean") &&
        (g.depends === undefined || condition(g.depends)) &&
        (g.achieved === undefined || condition(g.achieved)) &&
        (g.supersededBy === undefined ||
          (Array.isArray(g.supersededBy) &&
            g.supersededBy.length <= 128 &&
            new Set(g.supersededBy).size === g.supersededBy.length &&
            g.supersededBy.every((el: unknown) => id(el) && ids.has(el)))) &&
        (g.cost === undefined || dictionary(g.cost, quantity)) &&
        (g.catalogId === undefined || text(g.catalogId, 120)) &&
        (g.details === undefined || (record(g.details) && detail(g.details))),
      "invalid goal fields",
    );
  }
  check(
    p.allocations === undefined ||
      (record(p.allocations) &&
        Object.entries(p.allocations).every(
          ([g, cost]) => ids.has(g) && dictionary(cost, quantity),
        )),
    "invalid reservation",
  );
  check(
    record(a) &&
      only(a, ["facts", "stock", "reserve", "completed"]) &&
      dictionary(a.facts, (val) => val === null || scalar(val)) &&
      dictionary(a.stock, (val) => val === null || quantity(val)) &&
      dictionary(a.reserve, quantity) &&
      Array.isArray(a.completed) &&
      a.completed.length <= 128 &&
      new Set(a.completed).size === a.completed.length &&
      a.completed.every((g) => id(g) && ids.has(g)),
    "invalid account snapshot",
  );
  return v as unknown as StudioState;
}
export function parseStudio(s: string): StudioState {
  return state(input(s));
}
export function serializeStudio(s: StudioState): string {
  const serialized = JSON.stringify(s, null, 2);
  parseStudio(serialized);
  return serialized;
}
export function loadStudio(): StudioState | null {
  try {
    const current = localStorage.getItem(key);
    if (current) return parseStudio(current);
    // Migrate only one existing slot automatically, without rewriting it or implying game progress.
    for (let i = 0; i < 10; i++) {
      const legacy = localStorage.getItem("kk.studio.slot." + i);
      if (legacy) {
        try {
          return importLegacy(legacy);
        } catch {
          /* retained for manual recovery */
        }
      }
    }
  } catch {
    /* storage disabled; export remains usable */
  }
  return null;
}
export function loadPreviousStudio(): StudioState | null {
  try {
    const prev = localStorage.getItem(key + ".previous");
    return prev ? parseStudio(prev) : null;
  } catch {
    return null;
  }
}
export function saveStudio(s: StudioState) {
  const serialized = serializeStudio(s);
  const old = localStorage.getItem(key);
  if (old && old !== serialized) {
    try {
      parseStudio(old);
      localStorage.setItem(key + ".previous", old);
    } catch {
      /* keep a valid previous if possible */
    }
  }
  localStorage.setItem(key, serialized);
}
export function importLegacy(raw: string): StudioState {
  const v = input(raw);
  check(record(v), "old plan format");
  if (v.schema === "kk.progression/2") return state(v);
  const goals: Goal[] = [],
    account: Account = { facts: {}, stock: {}, reserve: {}, completed: [] };
  if (v.schema === "kk.studio/1") {
    check(
      Array.isArray(v.nodes) &&
        v.nodes.length <= 128 &&
        Array.isArray(v.edges) &&
        v.edges.length <= 1024,
      "old graph limits",
    );
    const ids = new Map<string, Goal>();
    for (const node of v.nodes) {
      check(
        record(node) &&
          id(node.id) &&
          !ids.has(node.id) &&
          record(node.data) &&
          text(node.data.name, 96) &&
          node.data.name.trim() &&
          typeof node.data.done === "boolean",
        "old node format",
      );
      const g: Goal = {
        id: node.id,
        tree: "custom",
        title: node.data.name,
        priority: 0,
        details: { legacy: true },
      };
      goals.push(g);
      ids.set(g.id, g);
      if (node.data.done) account.completed.push(g.id);
    }
    const pairs = new Set<string>(),
      incoming = new Map<string, Condition[]>();
    for (const edge of v.edges) {
      check(
        record(edge) &&
          id(edge.source) &&
          id(edge.target) &&
          ids.has(edge.source) &&
          ids.has(edge.target) &&
          edge.source !== edge.target,
        "old edge format",
      );
      const pair = edge.source + " " + edge.target;
      check(!pairs.has(pair), "duplicate edge");
      pairs.add(pair);
      incoming.set(edge.target, [
        ...(incoming.get(edge.target) ?? []),
        { goal: edge.source },
      ]);
    }
    for (const [target, all] of incoming) ids.get(target)!.depends = { all };
  } else if (v.schema === "kk.progress-plan/1") {
    const old = openGoals(raw);
    check(old.ok, "old resource plan is invalid");
    for (const r of old.plan.resources) account.stock[r.id] = r.available;
    for (const item of old.plan.goals) {
      const checks: Condition[] = (item.after ?? []).map((goal) => ({ goal }));
      const knownCost: Record<string, string> = {};
      const review = "legacy-budget:" + item.id;
      for (const [k, n] of Object.entries(item.spend ?? {})) {
        if (n === null) checks.push({ fact: review, equals: true });
        else knownCost[k] = n;
      }
      for (const [k, n] of Object.entries(item.minimum ?? {})) {
        if (n === null) checks.push({ fact: review, equals: true });
        else checks.push({ stock: k, atLeast: n });
      }
      if (item.done) account.completed.push(item.id);
      goals.push({
        id: item.id,
        tree: "custom",
        title: item.title,
        priority: 0,
        cost: knownCost,
        details: { legacy: true },
        ...(checks.length ? { depends: { all: checks } } : {}),
      });
    }
  } else throw new Error("unsupported plan version");
  return state({
    schema: "kk.progression/2",
    title: "Imported plan",
    plan: { version: 2, goals },
    account,
    revision: 0,
  });
}
