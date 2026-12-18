import { useState, useRef, useEffect } from "react";
import {
  ReactFlow,
  ReactFlowProvider,
  Background,
  Controls,
  MiniMap,
  MarkerType,
  Handle,
  Position,
  useReactFlow,
  type Node,
  type NodeProps,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import "./strategy.css";
import { t } from "./ui";
import type { Tree, Goal, Condition, Status } from "./progression2/model";
import { evaluateStudio } from "./progression2/observed";
import { ResourceBoard } from "./progression2/ResourceBoard";
import { Picture } from "./picture";
import { artKey } from "./recipePicker";
import { seedPlan, seedAccount } from "./progression2/seed";
import {
  loadStudio,
  loadPreviousStudio,
  saveStudio,
  parseStudio,
  serializeStudio,
  importLegacy,
  type StudioState,
} from "./progression2/persistence";
import { equipmentCatalog, makeEquipmentGoal } from "./progression2/equipment";
import { EquipmentPanel } from "./progression2/EquipmentPanel";
import { HiveEvolution, HiveThumbnail } from "./progression2/HiveEvolution";
import { milestoneCatalog, makeMilestone } from "./progression2/quests";
import { QuestAmuletPanel, QuestQueue } from "./progression2/QuestAmuletPanel";
const trees: Tree[] = [
  "equipment",
  "hive",
  "quest",
  "amulet",
  "resource",
  "custom",
];
const names = () => [
  t("Экипировка", "Equipment"),
  t("Эволюция улья", "Hive evolution"),
  t("Квесты", "Quests"),
  t("Амулеты", "Amulets"),
  t("Ресурсы", "Resources"),
  t("Свои цели", "Custom goals"),
];
const symbols = ["◇", "⬡", "☷", "✧", "◈", "✎"];
const label = (s: Status) =>
  ({
    ready: t("Доступно", "Ready"),
    unknown: t("Не хватает данных", "Unknown"),
    blocked: t("Ожидает", "Waiting"),
    conflict: t("Конфликт запасов", "Stock conflict"),
    cycle: t("Цикл", "Cycle"),
    done: t("Достигнуто", "Reached"),
    skipped: t("Пройдено", "Surpassed"),
  })[s];
function refs(c?: Condition): string[] {
  return !c
    ? []
    : "goal" in c
      ? [c.goal]
      : "all" in c
        ? c.all.flatMap(refs)
        : "any" in c
          ? c.any.flatMap(refs)
          : [];
}
function condition(c: Condition | undefined, gs: Goal[]): string {
  if (!c) return "—";
  if ("all" in c)
    return c.all.map((x) => condition(x, gs)).join(t(" и ", " and "));
  if ("any" in c)
    return c.any.map((x) => condition(x, gs)).join(t(" или ", " or "));
  if ("goal" in c) return gs.find((x) => x.id === c.goal)?.title ?? c.goal;
  if ("stock" in c) return c.stock + " ≥ " + c.atLeast;
  return c.fact;
}
function without(c: Condition | undefined, id: string): Condition | undefined {
  if (!c) return;
  if ("goal" in c) return c.goal === id ? undefined : c;
  if ("all" in c || "any" in c) {
    const a = ("all" in c ? c.all : c.any)
      .map((x) => without(x, id))
      .filter((x): x is Condition => !!x);
    return !a.length
      ? undefined
      : a.length === 1
        ? a[0]
        : "all" in c
          ? { all: a }
          : { any: a };
  }
  return c;
}
function reason(g: Goal, gs: Goal[], r: { status: Status; reason: string }) {
  if (r.reason.startsWith("Prerequisite:"))
    return t("Требуется: ", "Requires: ") + condition(g.depends, gs);
  if (r.reason.includes(": ")) {
    const [k, v] = r.reason.split(": ");
    return (
      k +
      " · " +
      ({
        "quantity unknown": t("запас не указан", "stock unknown"),
        "claimed by another goal": t(
          "запас зарезервирован другой целью",
          "reserved by a competing goal",
        ),
        "shortage or reserve floor": t(
          "не хватает свободного запаса",
          "insufficient unreserved stock",
        ),
      }[v] ?? v)
    );
  }
  return (
    (
      {
        cycle: t(
          "Обнаружена замкнутая зависимость",
          "Circular dependency detected",
        ),
        done: t("Достижение подтверждено", "Confirmed reached"),
        ready: t(
          "Условия выполнены в симуляции",
          "Requirements met in simulation",
        ),
        skipped: t(
          "Подтверждена более поздняя стадия",
          "Later stage confirmed",
        ),
      } as Partial<Record<Status, string>>
    )[r.status] ?? r.reason
  );
}
function Tile({ data }: NodeProps<Node<{ g: Goal; s: Status }>>) {
  const g = data.g;
  return (
    <div className={"strategy-node " + data.s}>
      <Handle type="target" position={Position.Left} />
      <small>
        {symbols[trees.indexOf(g.tree)]}　{label(data.s)}
      </small>
      {g.tree === "equipment" && (
        <Picture id={artKey(g.catalogId ?? g.title)} size={30} />
      )}
      <strong>{g.title}</strong>
      {g.tree === "hive" ? (
        <HiveThumbnail details={g.details} />
      ) : (
        <span>
          {Object.keys(g.cost ?? {})
            .slice(0, 2)
            .join(" · ") || names()[trees.indexOf(g.tree)]}
        </span>
      )}
      <Handle type="source" position={Position.Right} />
    </div>
  );
}
const types = { goal: Tile };
function start(): StudioState {
  try {
    const s = loadStudio();
    if (s) return s;
  } catch {}
  return {
    schema: "kk.progression/2",
    title: t("Пример стратегии", "Example strategy"),
    revision: 1,
    plan: seedPlan(),
    account: seedAccount(),
  };
}
function Studio() {
  const [s, S] = useState(start),
    [tree, T] = useState<Tree>("equipment"),
    [sel, J] = useState(""),
    [ins, I] = useState(false),
    [lib, L] = useState(false),
    [q, Q] = useState(""),
    [cat, C] = useState(""),
    [msg, M] = useState(""),
    [dep, D] = useState(""),
    [mode, B] = useState("all"),
    [positions, P] = useState<Record<string, { x: number; y: number }>>({}),
    [map, setMap] = useState(false);
  const root = useRef<HTMLElement>(null),
    file = useRef<HTMLInputElement>(null),
    past = useRef<StudioState[]>([]),
    future = useRef<StudioState[]>([]),
    rf = useReactFlow();
  const goals = s.plan.goals,
    visible = goals.filter((g) => g.tree === tree),
    g = goals.find((g) => g.id === sel),
    res = evaluateStudio(s);
  function fit() {
    setTimeout(
      () => rf.fitView({ padding: 0.15, duration: 190, maxZoom: 1.15 }),
      100,
    );
  }
  function write(next: StudioState) {
    past.current = [...past.current.slice(-38), s];
    future.current = [];
    S({ ...next, revision: s.revision + 1 });
    M("");
  }
  function change(gs: Goal[]) {
    write({ ...s, plan: { ...s.plan, goals: gs } });
  }
  function patch(v: Goal) {
    change(goals.map((x) => (x.id === v.id ? v : x)));
  }
  function undo(redo = false) {
    const a = redo ? future : past,
      b = redo ? past : future,
      n = a.current.pop();
    if (n) {
      b.current.push(s);
      S(n);
      M("");
    }
  }
  function select(x: Goal) {
    J(x.id);
    T(x.tree);
    I(true);
    L(false);
  }
  function add(x: Goal) {
    if (goals.length >= 128) return;
    change([...goals, x]);
    select(x);
    fit();
  }
  function link(a: string, b: string) {
    const v = goals.find((x) => x.id === b);
    if (!v || !a || a === b || refs(v.depends).includes(a)) return;
    const c: Condition = { goal: a };
    patch({
      ...v,
      depends: v.depends
        ? mode === "any"
          ? { any: [v.depends, c] }
          : { all: [v.depends, c] }
        : c,
    });
    D("");
  }
  useEffect(() => {
    fit();
  }, [tree, lib, ins, map]);
  const list =
    tree === "equipment"
      ? equipmentCatalog.map((x) => ({
          id: x.id,
          title: x.id,
          category: x.category,
        }))
      : tree === "quest" || tree === "amulet"
        ? milestoneCatalog
            .filter((x) => x.tree === tree)
            .map((x) => ({
              id: x.id,
              title: x.title,
              category: x.npc || names()[trees.indexOf(tree)],
            }))
        : tree === "resource"
          ? [
              "Royal Jelly",
              "Treat",
              "Honey",
              "Glue",
              "Glitter",
              "Spirit Petal",
            ].map((id) => ({ id, title: id, category: t("Запас", "Stock") }))
          : [
              {
                id: tree,
                title:
                  tree === "hive"
                    ? t("Целевой улей", "Target hive")
                    : t("Личная цель", "Personal milestone"),
                category: "",
              },
            ];
  function fromCatalog(id: string) {
    const found = goals.find(
      (v) =>
        v.tree === tree &&
        (v.catalogId === id ||
          (tree === "resource" && v.details?.resource === id)),
    );
    if (found && tree !== "hive" && tree !== "custom") {
      select(found);
      M(t("Цель уже есть в плане", "Already in your strategy"));
      return;
    }
    const uid = crypto.randomUUID();
    const item = list.find((x) => x.id === id)!;
    const v: Goal =
      tree === "equipment"
        ? makeEquipmentGoal(id, uid)
        : tree === "quest" || tree === "amulet"
          ? makeMilestone(id, uid)
          : {
              id: uid,
              title: item.title,
              tree,
              priority: 1,
              catalogId: id,
              ...(tree === "resource"
                ? { achieved: { stock: id, atLeast: "1" } }
                : {}),
            };
    add(v);
  }
  // Rank by explicit same-tree prerequisites; geography never changes eligibility.
  const levels = new Map<string, number>(),
    pending = new Set(visible.map((x) => x.id)),
    rows = new Map<number, number>();
  for (let pass = 0; pass < visible.length; pass++) {
    let changed = false;
    for (const x of visible) {
      if (!pending.has(x.id)) continue;
      const before = refs(x.depends).filter((id) =>
        visible.some((z) => z.id === id),
      );
      if (before.some((id) => !levels.has(id))) continue;
      levels.set(
        x.id,
        before.length
          ? 1 + Math.max(...before.map((id) => levels.get(id)!))
          : 0,
      );
      pending.delete(x.id);
      changed = true;
    }
    if (!changed) break;
  }
  function locationFor(x: Goal) {
    const rank = levels.get(x.id) ?? 0,
      index = rows.get(rank) ?? 0;
    rows.set(rank, index + 1);
    return { x: rank * 270, y: index * (tree === "hive" ? 340 : 153) };
  }
  const nodes = visible.map((x, i) => ({
    id: x.id,
    type: "goal",
    data: { g: x, s: res[x.id]?.status ?? "unknown" },
    position: { ...locationFor(x), ...positions[x.id] },
    selected: sel === x.id,
  }));
  const edges = visible.flatMap((x) =>
    refs(x.depends)
      .filter((id) => visible.some((z) => z.id === id))
      .map((id) => ({
        id: id + ">" + x.id,
        source: id,
        target: x.id,
        style: { stroke: "#b591ec", strokeWidth: 2 },
        markerEnd: { type: MarkerType.ArrowClosed, color: "#b591ec" },
        animated: false,
      })),
  );
  function exportFile() {
    const a = document.createElement("a"),
      u = URL.createObjectURL(
        new Blob([serializeStudio(s)], { type: "application/json" }),
      );
    a.href = u;
    a.download = "karta-strategy.json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(u), 500);
  }
  return (
    <section className="strat" ref={root}>
      <div className="strat-top">
        <div>
          <small>
            {s.title} · {t("Ручная симуляция", "Manual simulation")}
          </small>
          <h1>{t("Стратегия развития", "Progression strategy")}</h1>
        </div>
        <button
          onClick={() => {
            try {
              saveStudio(s);
              M(t("Сохранено на устройстве", "Saved on this device"));
            } catch {
              M(t("Не удалось сохранить", "Save unavailable"));
            }
          }}
        >
          {t("Сохранить", "Save")}
        </button>
      </div>
      <div className="strat-navframe">
        <nav className="strat-tabs">
          {trees.map((tr, i) => (
            <button
              key={tr}
              aria-pressed={tr === tree}
              onClick={() => {
                T(tr);
                J("");
                I(false);
                L(false);
                Q("");
                C("");
              }}
            >
              {symbols[i]}　{names()[i]}
            </button>
          ))}
        </nav>
        <span aria-hidden="true" className="strat-slide">
          ›
        </span>
      </div>
      <div className="strat-tools">
        <h2>{names()[trees.indexOf(tree)]}</h2>
        <button
          className="add-goal"
          onClick={() => {
            L(!lib);
            I(false);
          }}
        >
          ＋ {t("Из каталога", "Add from catalog")}
        </button>
        <button
          className="strat-switch"
          onClick={() => {
            setMap(!map);
            fit();
          }}
        >
          {map ? t("Список", "List") : t("Карта", "Map")}
        </button>
        <button
          aria-label="Undo"
          disabled={!past.current.length}
          onClick={() => undo()}
        >
          ↶
        </button>
        <button
          aria-label="Redo"
          disabled={!future.current.length}
          onClick={() => undo(true)}
        >
          ↷
        </button>
        <button
          title={t("Раскладка", "Arrange")}
          onClick={() => {
            P({});
            fit();
          }}
        >
          ⊞
        </button>
        <button
          title={t("Полный экран", "Fullscreen")}
          onClick={() => {
            if (document.fullscreenElement) void document.exitFullscreen();
            else
              root.current
                ?.requestFullscreen?.()
                .catch(() => M(t("Недоступно", "Unavailable")));
          }}
        >
          ⛶
        </button>
      </div>
      <div className={"strat-grid " + (lib || (ins && g) ? "with-side" : "")}>
        <div className={"strat-stage " + (map ? "mobile-map" : "")}>
          <ReactFlow
            key={tree}
            nodes={nodes}
            edges={edges}
            nodeTypes={types}
            onNodeClick={(_, n) => select(n.data.g)}
            onNodeDrag={(_, n) => P((o) => ({ ...o, [n.id]: n.position }))}
            onConnect={(e) => link(e.source, e.target)}
            fitView
            fitViewOptions={{ maxZoom: 1.15 }}
            colorMode="dark"
            minZoom={0.12}
          >
            <Background color="#54475f" gap={24} />
            <Controls showInteractive={false} />
            <MiniMap pannable zoomable nodeColor="#a080bd" />
          </ReactFlow>
          {!visible.length && (
            <p className="strat-empty">
              {t(
                "Добавьте первую цель из каталога",
                "Add a goal from the catalog",
              )}
            </p>
          )}
        </div>
        <div className={"strat-itinerary " + (map ? "hide-mobile" : "")}>
          {visible.map((x, i) => (
            <button key={x.id} onClick={() => select(x)}>
              <small>{String(i + 1).padStart(2, "0")}</small>
              <div>
                <strong>{x.title}</strong>
                <span>{label(res[x.id]?.status ?? "unknown")}</span>
              </div>
              <b>›</b>
            </button>
          ))}
          {!visible.length && <p>{t("Пока нет целей", "No goals yet")}</p>}
        </div>
        {(lib || (ins && g)) && (
          <section className="strat-side">
            <button
              className="strat-close"
              aria-label="Close"
              onClick={() => {
                L(false);
                I(false);
              }}
            >
              ×
            </button>
            {lib ? (
              <>
                <h3>{t("Библиотека целей", "Goal library")}</h3>
                <input
                  aria-label="Search catalog"
                  placeholder={t("Найти…", "Search…")}
                  value={q}
                  onChange={(e) => Q(e.target.value)}
                />
                <select
                  aria-label="Category"
                  value={cat}
                  onChange={(e) => C(e.target.value)}
                >
                  <option value="">
                    {t("Все категории", "All categories")}
                  </option>
                  {[...new Set(list.map((x) => x.category))]
                    .filter(Boolean)
                    .map((x) => (
                      <option key={x}>{x}</option>
                    ))}
                </select>
                {list
                  .filter(
                    (x) =>
                      (!cat || x.category === cat) &&
                      x.title.toLowerCase().includes(q.toLowerCase()),
                  )
                  .map((x) => (
                    <button key={x.id} onClick={() => fromCatalog(x.id)}>
                      {x.title}
                      <span>＋</span>
                    </button>
                  ))}
              </>
            ) : (
              g && (
                <>
                  <small>{label(res[g.id].status)}</small>
                  <h3>{g.title}</h3>
                  <p>{reason(g, goals, res[g.id])}</p>
                  {g.tree === "equipment" && g.catalogId && (
                    <EquipmentPanel
                      item={g.catalogId}
                      stock={s.account.stock}
                      reserve={s.account.reserve}
                    />
                  )}
                  {g.tree === "hive" && (
                    <HiveEvolution
                      details={g.details}
                      onChange={(details) => patch({ ...g, details })}
                    />
                  )}
                  {(g.tree === "quest" || g.tree === "amulet") && (
                    <QuestAmuletPanel goal={g} goals={goals} onChange={patch} />
                  )}
                  {g.tree === "resource" && g.catalogId && (
                    <label>
                      {t("Целевой запас", "Target stock")}
                      <input
                        inputMode="numeric"
                        value={
                          g.achieved && "atLeast" in g.achieved
                            ? g.achieved.atLeast
                            : ""
                        }
                        onChange={(e) =>
                          /^\d{0,30}$/.test(e.target.value) &&
                          patch({
                            ...g,
                            achieved: {
                              stock: g.catalogId!,
                              atLeast: e.target.value || "0",
                            },
                          })
                        }
                      />
                    </label>
                  )}
                  <label>
                    {t("Название", "Title")}
                    <input
                      value={g.title}
                      maxLength={96}
                      onChange={(e) => patch({ ...g, title: e.target.value })}
                    />
                  </label>
                  <label>
                    {t("Приоритет", "Priority")}
                    <input
                      type="number"
                      value={g.priority}
                      onChange={(e) =>
                        patch({
                          ...g,
                          priority: Math.max(
                            0,
                            Math.min(
                              100,
                              Math.trunc(Number(e.target.value) || 0),
                            ),
                          ),
                        })
                      }
                    />
                  </label>
                  <label>
                    <input
                      type="checkbox"
                      checked={!!g.optional}
                      onChange={(e) =>
                        patch({ ...g, optional: e.target.checked })
                      }
                    />{" "}
                    {t("Необязательная цель", "Optional goal")}
                  </label>
                  <button
                    onClick={() =>
                      write({
                        ...s,
                        account: {
                          ...s.account,
                          completed: s.account.completed.includes(g.id)
                            ? s.account.completed.filter((x) => x !== g.id)
                            : [...s.account.completed, g.id],
                        },
                      })
                    }
                  >
                    {s.account.completed.includes(g.id)
                      ? t("Снять отметку", "Unmark reached")
                      : t("Отметить достигнутой", "Mark reached")}
                  </button>
                  <h4>{t("Зависит от", "Prerequisites")}</h4>
                  {refs(g.depends).map((id, i) => (
                    <div key={id + i}>
                      <button
                        onClick={() => {
                          const x = goals.find((y) => y.id === id);
                          if (x) select(x);
                        }}
                      >
                        {goals.find((x) => x.id === id)?.title ?? id} ↗
                      </button>
                      <button
                        onClick={() =>
                          patch({ ...g, depends: without(g.depends, id) })
                        }
                      >
                        {t("Убрать условие", "Remove condition")}
                      </button>
                    </div>
                  ))}
                  <select
                    aria-label="AND / OR"
                    value={mode}
                    onChange={(e) => B(e.target.value)}
                  >
                    <option value="all">AND</option>
                    <option value="any">OR</option>
                  </select>
                  <select
                    aria-label="Prerequisite"
                    value={dep}
                    onChange={(e) => D(e.target.value)}
                  >
                    <option value="">
                      {t("Выбрать цель", "Select a goal")}
                    </option>
                    {goals
                      .filter((x) => x.id !== g.id)
                      .map((x) => (
                        <option key={x.id} value={x.id}>
                          {names()[trees.indexOf(x.tree)]} · {x.title}
                        </option>
                      ))}
                  </select>
                  <button disabled={!dep} onClick={() => link(dep, g.id)}>
                    {t("Добавить условие", "Add prerequisite")}
                  </button>
                  <button
                    onClick={() => {
                      if (
                        goals.some(
                          (x) =>
                            x.id !== g.id &&
                            (refs(x.depends).includes(g.id) ||
                              refs(x.achieved).includes(g.id) ||
                              x.supersededBy?.includes(g.id)),
                        )
                      ) {
                        M(
                          t(
                            "Цель нужна другому этапу",
                            "Another stage depends on this goal",
                          ),
                        );
                        return;
                      }
                      const allocations = { ...s.plan.allocations };
                      delete allocations[g.id];
                      write({
                        ...s,
                        plan: {
                          ...s.plan,
                          goals: goals.filter((x) => x.id !== g.id),
                          allocations,
                        },
                        account: {
                          ...s.account,
                          completed: s.account.completed.filter(
                            (id) => id !== g.id,
                          ),
                        },
                      });
                      I(false);
                      J("");
                    }}
                  >
                    {t("Удалить цель", "Remove goal")}
                  </button>
                  <button
                    onClick={() =>
                      add({
                        ...g,
                        id: crypto.randomUUID(),
                        title: g.title.slice(0, 93) + " ②",
                      })
                    }
                  >
                    {t("Создать копию", "Duplicate goal")}
                  </button>
                </>
              )
            )}
          </section>
        )}
      </div>
      {tree === "quest" && (
        <QuestQueue goals={goals} statuses={res} onPick={select} />
      )}
      {tree === "resource" && <ResourceBoard state={s} onChange={write} />}
      {tree === "amulet" && (
        <section className="strat-observed">
          <h3>{t("Состояние аккаунта", "Account observations")}</h3>
          {[
            ["ssa-eligible", t("Доступ к SSA подтверждён", "Eligible for SSA")],
            [
              "milestone:supreme-star",
              t("Подходящий SSA получен", "Suitable SSA obtained"),
            ],
          ].map(([k, n]) => (
            <label key={k}>
              {n}
              <select
                value={String(s.account.facts[k] ?? "unknown")}
                onChange={(e) =>
                  write({
                    ...s,
                    account: {
                      ...s.account,
                      facts: {
                        ...s.account.facts,
                        [k]:
                          e.target.value === "unknown"
                            ? null
                            : e.target.value === "true",
                      },
                    },
                  })
                }
              >
                <option value="unknown">{t("Неизвестно", "Unknown")}</option>
                <option value="true">{t("Да", "Yes")}</option>
                <option value="false">{t("Нет", "No")}</option>
              </select>
            </label>
          ))}
        </section>
      )}
      <details className="strat-transfer">
        <summary>
          {t("Сохранённые планы и обмен", "Saved plans and transfer")}
        </summary>
        <button
          onClick={() => {
            try {
              const x = loadStudio();
              if (!x) throw Error();
              write(x);
              J("");
              I(false);
            } catch {
              M(t("Нет сохранённого плана", "No saved plan"));
            }
          }}
        >
          {t("Открыть сохранённый план", "Open saved plan")}
        </button>
        <button
          onClick={() => {
            try {
              const x = loadPreviousStudio();
              if (!x) throw Error();
              write(x);
              J("");
              I(false);
            } catch {
              M(t("Предыдущей версии нет", "Previous version unavailable"));
            }
          }}
        >
          {t("Предыдущая версия", "Previous version")}
        </button>
        <button
          onClick={() => {
            write({
              ...s,
              title: t("Мой план", "My plan"),
              plan: { version: 2, goals: [] },
              account: { facts: {}, stock: {}, reserve: {}, completed: [] },
            });
            J("");
            I(false);
          }}
        >
          {t("Начать пустой план", "Start empty plan")}
        </button>
        <button
          onClick={() => {
            try {
              exportFile();
            } catch {
              M(
                t(
                  "Проверьте названия и параметры целей",
                  "Check goal names and parameters",
                ),
              );
            }
          }}
        >
          {t("Экспорт", "Export")}
        </button>
        <button onClick={() => file.current?.click()}>
          {t("Импорт", "Import")}
        </button>
        <input
          ref={file}
          type="file"
          accept=".json"
          hidden
          onChange={async (e) => {
            const f = e.target.files?.[0];
            e.target.value = "";
            if (!f) return;
            try {
              if (f.size > 1000000) throw Error();
              const txt = await f.text();
              let x;
              try {
                x = parseStudio(txt);
              } catch {
                x = importLegacy(txt);
              }
              write(x);
              J("");
              I(false);
            } catch {
              M(t("Файл не принят", "Invalid file"));
            }
          }}
        />
      </details>
      <p role="status">{msg}</p>
    </section>
  );
}
export function ProgressionPreviewPanel() {
  return (
    <ReactFlowProvider>
      <Studio />
    </ReactFlowProvider>
  );
}
