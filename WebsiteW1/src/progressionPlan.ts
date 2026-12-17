/** W5 offline, declarative planning prototype. No game/profile/net/storage APIs. */
const SCHEMA = "kk.progress-plan/1";
const MAX_BYTES = 65_536;
const encoder = new TextEncoder();
const unsafe = new Set(["__proto__", "prototype", "constructor"]);
type Bag = Record<string, unknown>;
type Counts = Map<string, bigint | null>;
type Resource = { id: string; label: string; available: bigint | null };
type Goal = { id: string; title: string; after: string[]; done: boolean; spend: Counts; minimum: Counts };
export type PlanError = { ok: false; code: string; at?: string };
export type GoalPreview = {
  id: string; title: string; status: "done" | "dependencies" | "short" | "unknown" | "reviewable";
  waitingFor: string[]; short: string[]; unknown: string[];
};
export type BudgetPreview = {
  id: string; label: string; available: string | null; total: string | null;
  knownSubtotal: string; shortage: string | null; shortageLowerBound: string | null;
};
export type PlanPreview = PlanError | { ok: true; json: string; goals: GoalPreview[]; resources: BudgetPreview[] };
class Problem extends Error {
  code: string;
  at?: string;
  constructor(code: string, at?: string) { super(code); this.code = code; this.at = at; }
}
function fail(code: string, at?: string): never { throw new Problem(code, at); }
function fault(e: unknown): PlanError {
  if (!(e instanceof Problem)) throw e;
  return { ok: false, code: e.code, ...(e.at ? { at: e.at } : {}) };
}
function isBag(x: unknown): x is Bag { return x !== null && typeof x === "object" && !Array.isArray(x); }
function safeText(s: string) {
  // Unicode mode pairs valid surrogates; only unpaired code units match here.
  return !/[\u0000-\u001f\u007f-\u009f\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069\ud800-\udfff]/u.test(s);
}

// Short bounded JSON reader: rejects duplicate *decoded* keys instead of
// accepting the last one. Only integer JSON literals; budgets use strings.
function read(text: string): unknown {
  if (typeof text !== "string" || text.length > MAX_BYTES || encoder.encode(text).length > MAX_BYTES) fail("size");
  let i = 0, nodes = 0;
  const ws = () => { while (i < text.length && " \t\r\n".includes(text[i])) i++; };
  function string(): string {
    const start = i++;
    let escaped = false;
    while (i < text.length) {
      const c = text[i++];
      if (escaped) { escaped = false; continue; }
      if (c === "\\") { escaped = true; continue; }
      if (c === '"') {
        let v: unknown;
        try { v = JSON.parse(text.slice(start, i)); } catch { fail("json"); }
        if (typeof v !== "string" || v.length > 256 || !safeText(v)) fail("text");
        return v;
      }
    }
    return fail("json");
  }
  function value(depth: number): unknown {
    if (depth > 12 || ++nodes > 4096) fail("complexity");
    ws();
    const c = text[i];
    if (c === '"') return string();
    if (c === "{" || c === "[") {
      const array = c === "[", close = array ? "]" : "}";
      const a: unknown[] = [], o: Bag = Object.create(null);
      i++; ws();
      if (text[i] === close) { i++; return array ? a : o; }
      let n = 0;
      for (;;) {
        if (++n > 300) fail("container_size");
        if (array) a.push(value(depth + 1));
        else {
          ws(); if (text[i] !== '"') fail("json");
          const key = string();
          if (encoder.encode(key).length > 64 || unsafe.has(key)) fail("key");
          if (Object.hasOwn(o, key)) fail("duplicate_key");
          ws(); if (text[i++] !== ":") fail("json");
          o[key] = value(depth + 1);
        }
        ws();
        const next = text[i++];
        if (next === close) return array ? a : o;
        if (next !== ",") fail("json");
      }
    }
    for (const [word, result] of [["null", null], ["true", true], ["false", false]] as const) {
      if (text.startsWith(word, i)) { i += word.length; return result; }
    }
    const number = /-?(?:0|[1-9][0-9]*)/y;
    number.lastIndex = i;
    const match = number.exec(text);
    if (!match || match[0].length > 16 || !Number.isSafeInteger(Number(match[0]))) fail("json");
    i = number.lastIndex;
    return Number(match[0]);
  }
  const doc = value(0); ws();
  if (i !== text.length) fail("json");
  return doc;
}
function exact(x: unknown, required: string[], optional: string[] = [], at?: string): Bag {
  if (!isBag(x) || !required.every(k => Object.hasOwn(x, k)) ||
      Object.keys(x).some(k => !required.includes(k) && !optional.includes(k))) fail("shape", at);
  return x;
}
function id(x: unknown, at?: string): string {
  if (typeof x !== "string" || !/^[a-z][a-z0-9_-]{0,47}$/.test(x) || unsafe.has(x)) fail("id", at);
  return x;
}
function label(x: unknown, at: string): string {
  if (typeof x !== "string" || !x.trim() || Array.from(x).length > 96) fail("label", at);
  return x;
}
function quantity(x: unknown, at: string): bigint | null {
  if (x === null) return null;
  if (typeof x !== "string" || !/^(?:0|[1-9][0-9]{0,29})$/.test(x)) fail("quantity", at);
  return BigInt(x);
}
function ids(x: unknown, limit: number, at: string): string[] {
  if (!Array.isArray(x) || x.length > limit) fail("id_list", at);
  const a = x.map(v => id(v, at));
  if (new Set(a).size !== a.length) fail("duplicate_reference", at);
  return a;
}
function counts(x: unknown, resources: Map<string, Resource>, at: string): Counts {
  if (!isBag(x) || Object.keys(x).length > 64) fail("resource_map", at);
  const result: Counts = new Map();
  for (const [name, raw] of Object.entries(x)) {
    if (!resources.has(name)) fail("undeclared_resource", at);
    result.set(name, quantity(raw, at));
  }
  return result;
}

export function previewPlan(text: string): PlanPreview {
  try {
    const p = exact(read(text), ["schema", "targets", "resources", "goals"]);
    if (p.schema !== SCHEMA) fail("version");
    if (!Array.isArray(p.resources) || p.resources.length > 64) fail("resources");
    if (!Array.isArray(p.goals) || !p.goals.length || p.goals.length > 128) fail("goals");
    const resources = new Map<string, Resource>();
    for (const [i, raw] of p.resources.entries()) {
      const at = "resources[" + i + "]", v = exact(raw, ["id", "available"], ["label"], at);
      const k = id(v.id, at);
      if (resources.has(k)) fail("duplicate_resource", k);
      resources.set(k, { id: k, label: v.label === undefined ? k : label(v.label, at), available: quantity(v.available, at) });
    }
    const goals = new Map<string, Goal>();
    let edges = 0;
    for (const [i, raw] of p.goals.entries()) {
      const at = "goals[" + i + "]", v = exact(raw, ["id", "title"], ["after", "spend", "minimum", "done"], at);
      const k = id(v.id, at);
      if (goals.has(k)) fail("duplicate_goal", k);
      if (v.done !== undefined && typeof v.done !== "boolean") fail("done", k);
      const after = ids(v.after === undefined ? [] : v.after, 32, k);
      if ((edges += after.length) > 1024) fail("edges");
      goals.set(k, {
        id: k, title: label(v.title, k), done: v.done === true, after,
        spend: counts(v.spend === undefined ? {} : v.spend, resources, k),
        minimum: counts(v.minimum === undefined ? {} : v.minimum, resources, k),
      });
    }
    const targets = ids(p.targets, 128, "targets");
    if (!targets.length || targets.some(k => !goals.has(k))) fail("targets");
    for (const g of goals.values()) {
      if (g.after.some(k => !goals.has(k))) fail("unknown_dependency", g.id);
    }
    // Kahn scan bounded by 128 nodes; original order breaks independent ties.
    const seen = new Set<string>(), order: Goal[] = [];
    while (order.length < goals.size) {
      const next = Array.from(goals.values()).find(g => !seen.has(g.id) && g.after.every(k => seen.has(k)));
      if (!next) fail("cycle");
      seen.add(next.id); order.push(next);
    }
    const relevant = new Set<string>(), stack = [...targets];
    while (stack.length) {
      const k = stack.pop()!;
      if (!relevant.has(k)) { relevant.add(k); stack.push(...goals.get(k)!.after); }
    }
    for (const g of goals.values()) {
      if (!relevant.has(g.id)) fail("outside_targets", g.id);
      if (g.done && g.after.some(k => !goals.get(k)!.done)) fail("done_dependency", g.id);
    }
    const totals = new Map<string, {sum: bigint; complete: boolean}>();
    for (const k of resources.keys()) totals.set(k, {sum: 0n, complete: true});
    const steps: GoalPreview[] = [];
    for (const g of order) {
      const waitingFor = g.after.filter(k => !goals.get(k)!.done);
      const short = new Set<string>(), unknown = new Set<string>();
      if (!g.done) {
        for (const [k, n] of g.spend) {
          const t = totals.get(k)!;
          if (n === null) t.complete = false;
          else t.sum += n;
        }
        for (const field of [g.spend, g.minimum]) for (const [k, n] of field) {
          const have = resources.get(k)!.available;
          if (n === null || (n > 0n && have === null)) unknown.add(k);
          else if (have !== null && have < n) short.add(k);
        }
      }
      steps.push({id:g.id,title:g.title,waitingFor,short:[...short],unknown:[...unknown],
        status:g.done?"done":waitingFor.length?"dependencies":short.size?"short":unknown.size?"unknown":"reviewable"});
    }
    const budgets: BudgetPreview[] = Array.from(resources.values(), r => {
      const {sum, complete} = totals.get(r.id)!;
      const lower = r.available === null ? null : (sum > r.available ? sum - r.available : 0n).toString();
      return {id:r.id,label:r.label,available:r.available?.toString() ?? null,knownSubtotal:sum.toString(),
        total:complete?sum.toString():null,shortage:complete?lower:null,shortageLowerBound:lower};
    });
    return {ok:true,json:JSON.stringify(p),goals:steps,resources:budgets};
  } catch (e) { return fault(e); }
}

/** Loss-limited one-way conversion of plain numeric bee-count milestones only.
 * Never exports a native route or interprets a game action/optional flag.
 */
export function fromBeeMilestones(text: string): {ok:true; json:string} | PlanError {
  try {
    let a = read(text);
    if (isBag(a)) {
      const keys = Object.keys(a);
      if (keys.length !== 1 || !["route","Route"].includes(keys[0])) fail("native_shape");
      a = a[keys[0]];
    }
    if (!Array.isArray(a) || a.length < 1 || a.length > 128) fail("native_size");
    const goals = a.map((raw, i) => {
      const v = exact(raw, ["Type","Data"], [], "step[" + i + "]");
      if (v.Type !== "Bees" || typeof v.Data !== "number" || !Number.isInteger(v.Data) || v.Data < 1 || v.Data > 50)
        fail("native_milestone_only", "step[" + i + "]");
      return {id:"step-"+(i+1), title:"Bee count: "+v.Data, after:i?["step-"+i]:[], minimum:{"bee-count":String(v.Data)}};
    });
    const json=JSON.stringify({schema:SCHEMA,targets:[goals[goals.length-1].id],resources:[{id:"bee-count",available:null}],goals});
    const result=previewPlan(json);
    if (!result.ok) return result;
    return {ok:true,json:result.json};
  } catch (e) { return fault(e); }
}

/** Only edits a validated private in-memory document. Cannot produce a native route. */
export type ManualGoal={id:string;title:string;after?:string[];done?:boolean;spend?:Record<string,string|null>;minimum?:Record<string,string|null>};
export type ManualResource={id:string;label?:string;available:string|null};
export type Draft={schema:"kk.progress-plan/1";targets:string[];resources:ManualResource[];goals:ManualGoal[]};
type InputCost={resource:string;mode:"set"|"unknown"|"remove";amount:string};
export type GoalChange={mode:"add"|"edit";id:string;title:string;after:string[];done:boolean;cost?:InputCost};
export function openGoals(source:string): {ok:true;plan:Draft}|PlanError {
  if(source==="") return {ok:true,plan:{schema:"kk.progress-plan/1",targets:[],resources:[],goals:[]}};
  const r=previewPlan(source);
  return r.ok?{ok:true,plan:JSON.parse(r.json) as Draft}:r;
}
export function editGoal(source:string,c:GoalChange):{ok:true;json:string}|PlanError {
  const d=openGoals(source);if(!d.ok)return d;
  const p=d.plan, existing=p.goals.find(g=>g.id===c.id);
  if(c.mode==="add"&&existing)return {ok:false,code:"duplicate_goal"};
  if(c.mode==="edit"&&!existing)return {ok:false,code:"missing_goal"};
  if(c.mode!=="edit"&&c.mode!=="add")return {ok:false,code:"shape"};
  const g:ManualGoal=existing||{id:c.id,title:c.title};
  g.title=c.title;g.after=c.after;g.done=c.done;
  if(c.cost){
    const {resource,mode,amount}=c.cost;
    if(!p.resources.some(r=>r.id===resource))return {ok:false,code:"undeclared_resource"};
    if(mode!=="set"&&mode!=="unknown"&&mode!=="remove")return {ok:false,code:"quantity"};
    if(mode==="remove") {if(g.spend)delete g.spend[resource];}
    else {g.spend??={};g.spend[resource]=mode==="unknown"?null:amount;}
  }
  if(!existing){p.goals.push(g);p.targets.push(g.id);}
  const check=previewPlan(JSON.stringify(p));
  if(!check.ok)return check;
  const pretty=JSON.stringify(p,null,2);
  return {ok:true,json:new TextEncoder().encode(pretty).length<=65536?pretty:check.json};
}
