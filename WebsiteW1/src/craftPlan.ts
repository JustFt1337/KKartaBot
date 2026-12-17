/** Manual Blender planning; no accounts, network, snapshots or persistent storage. */
export type RecipeSpec = { output: number; minutes: number; ingredients: ReadonlyArray<readonly [string, number]> };
export type Recipes = ReadonlyMap<string, RecipeSpec>;
export type RecipeGoal = { item: string; quantity: number };
export type CraftLine = {
  item: string; required: bigint; fromStock: bigint; fromQueue: bigint; missing: bigint;
  batches: bigint; surplus: bigint; minutes: bigint; external: bigint;
};
export type CraftError = "catalog" | "cycle" | "goal" | "inventory" | "queue" | "skip";
export type CraftResult = { ok: false; reason: CraftError } | { ok: true; lines: CraftLine[]; minutes: bigint };
const validInt = (n: unknown, min: number) => typeof n === "number" && Number.isSafeInteger(n) && n >= min;
const validKey = (s: string) => typeof s === "string" && s.length > 0 && s.length <= 100 && s.trim() === s;
const min = (a: bigint, b: bigint) => a < b ? a : b;

// The sole live catalog is the existing W0 data. An invalid column returns no catalog rather than substituting a name.
export function fromKartaCatalog(names: readonly string[], indexed: Readonly<Record<string, Readonly<Record<string, number>>>>): Recipes {
  const result = new Map<string, RecipeSpec>();
  if (!Array.isArray(names) || !indexed || typeof indexed !== "object" || Array.isArray(indexed)) return result;
  if (new Set(names).size !== names.length || names.some(name => !validKey(name))) return result;
  for (const [product, costs] of Object.entries(indexed)) {
    if (!costs || typeof costs !== "object" || Array.isArray(costs)) return new Map();
    const ingredients: [string, number][] = [];
    for (const [index, count] of Object.entries(costs)) {
      if (!/^(0|[1-9]\d*)$/.test(index) || !names[Number(index)] || !validInt(count, 1)) return new Map();
      ingredients.push([names[Number(index)], count]);
    }
    // Current six W0 Blender recipes yield one item after five base in-game minutes.
    // Unknown future products must get their own explicit output/time review.
    if (!["Glue", "Enzymes", "Red Extract", "Blue Extract", "Oil", "Gumdrops"].includes(product)) return new Map();
    result.set(product, {output: 1, minutes: 5, ingredients});
  }
  return result.size === 6 ? result : new Map();
}

export function planCraft(recipes: Recipes, goals: readonly RecipeGoal[], stock: ReadonlyMap<string, number>,
  queue: ReadonlyMap<string, number>, external: ReadonlySet<string> = new Set()): CraftResult {
  const all = new Set<string>();
  if (!recipes.size || recipes.size > 256) return {ok:false,reason:"catalog"};
  for (const [key, r] of recipes) {
    if (!validKey(key) || !validInt(r.output,1) || !validInt(r.minutes,0) || !r.ingredients.length || r.ingredients.length > 100)
      return {ok:false,reason:"catalog"};
    const unique = new Set<string>();
    for (const [item, count] of r.ingredients) {
      if (!validKey(item) || !validInt(count,1) || unique.has(item)) return {ok:false,reason:"catalog"};
      unique.add(item); all.add(item);
    }
    all.add(key);
  }
  if (!goals.length || goals.length > 20 || goals.some(g => !recipes.has(g.item) || !validInt(g.quantity,1) || g.quantity > 1e6))
    return {ok:false,reason:"goal"};
  for (const [k,v] of stock) if (!all.has(k) || !validInt(v,0)) return {ok:false,reason:"inventory"};
  for (const [k,v] of queue) if (!recipes.has(k) || !validInt(v,0)) return {ok:false,reason:"queue"};
  for (const k of external) if (!recipes.has(k)) return {ok:false,reason:"skip"};

  // Consumers must be processed before dependencies so all parents contribute
  // to a single demand. This prevents double-spending stock or rounding each branch separately.
  const active = new Set<string>(), done = new Set<string>(), order: string[] = [];
  function visit(key: string): boolean {
    if (active.has(key)) return false;
    if (done.has(key)) return true;
    active.add(key);
    for (const [ingredient] of recipes.get(key)?.ingredients || []) if (!visit(ingredient)) return false;
    active.delete(key); done.add(key); order.push(key); return true;
  }
  for (const key of recipes.keys()) if (!visit(key)) return {ok:false,reason:"cycle"};
  const demand = new Map<string,bigint>(), lines: CraftLine[] = [];
  const add = (k: string, n: bigint) => demand.set(k,(demand.get(k) || 0n) + n);
  for (const g of goals) add(g.item,BigInt(g.quantity));
  let minutes = 0n;
  for (const item of order.reverse()) {
    const required = demand.get(item) || 0n;
    if (!required) continue;
    const fromStock = min(required,BigInt(stock.get(item) || 0));
    const fromQueue = min(required-fromStock,BigInt(queue.get(item) || 0));
    const missing = required-fromStock-fromQueue;
    const r = recipes.get(item);
    let batches = 0n, surplus = 0n, time = 0n, obtain = missing;
    if (missing && r && !external.has(item)) {
      const out = BigInt(r.output);
      batches = (missing + out - 1n) / out;
      surplus = batches * out - missing;
      time = batches * BigInt(r.minutes); minutes += time; obtain = 0n;
      for (const [key,count] of r.ingredients) add(key,batches * BigInt(count));
    }
    lines.push({item,required,fromStock,fromQueue,missing,batches,surplus,minutes:time,external:obtain});
  }
  return {ok:true, lines, minutes};
}
