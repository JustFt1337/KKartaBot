import { useState, useRef, useEffect } from "react";
import {
  ReactFlow,
  ReactFlowProvider,
  Background,
  Controls,
  MiniMap,
  useReactFlow,
  applyNodeChanges,
  applyEdgeChanges,
  Handle,
  Position,
  type Node,
  type Edge,
  type NodeProps,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import "./studioGraph.css";
import { BondPanel, useBondPlanner } from "./bondPanel";
import { ProgressionAdvanced } from "./progressionAdvanced";
import { t } from "./ui";
const kinds = [
  ["Цель", "Goal"],
  ["Ресурс", "Resource"],
  ["Экипировка", "Equipment"],
  ["Улей", "Hive"],
  ["Квест", "Quest"],
  ["Условие", "Condition"],
  ["Веха", "Milestone"],
  ["Проверка", "Manual check"],
  ["Развилка", "Branch"],
  ["Группа", "Group"],
];
const tracks = [
  ["Экипировка", "Equipment"],
  ["Уровни пчёл", "Bee levels"],
  ["Квесты", "Quests"],
  ["Улей", "Hive"],
  ["Запасы", "Resources"],
  ["Gifted-пчёлы", "Gifted bees"],
  ["Амулеты", "Amulets"],
  ["Beequips", "Beequips"],
  ["Плантеры", "Planters"],
  ["Мой план", "Custom"],
];
const glyph = ["◎", "◆", "⬡", "⬢", "✦", "◇", "⚑", "✓", "⑂", "▦"];
type Data = { name: string; kind: number; done: boolean };
type N = Node<Data>;
type Graph = { nodes: N[]; edges: Edge[] };
const label = (i: number) => t(kinds[i][0], kinds[i][1]);
const node = (
  id: string,
  name: string,
  kind: number,
  x: number,
  y: number,
): N => ({
  id,
  type: "karta",
  position: { x, y },
  data: { name, kind, done: false },
});
function template(v: number): Graph {
  if (v > 2)
    return {
      nodes: [
        node(
          "start",
          t("Проверить требования", "Review requirements"),
          7,
          0,
          85,
        ),
        node("target", t(tracks[v][0], tracks[v][1]), 0, 255, 85),
      ],
      edges: [{ id: "prerequisite", source: "start", target: "target" }],
    };
  let names =
    v === 1
      ? [
          t("Выбрать пчелу", "Choose a bee"),
          t("Проверить Bond", "Check bond"),
          t("Подготовить лакомства", "Gather treats"),
          t("Повысить уровень", "Raise bee level"),
        ]
      : v === 2
        ? [
            t("Выбрать задание", "Choose a quest"),
            t("Записать условия", "List requirements"),
            t("Проверить прогресс", "Review progress"),
            t("Завершить квест", "Finish quest"),
          ]
        : [
            t("Выбрать предмет", "Choose equipment"),
            t("Проверить рецепт", "Check recipe"),
            t("Собрать материалы", "Gather materials"),
            t("Обновить экипировку", "Upgrade equipment"),
          ];
  return {
    nodes: names.map((s, i) =>
      node(
        "n" + i,
        s,
        [
          [2, 7, 1, 0],
          [3, 7, 1, 0],
          [4, 5, 7, 0],
        ][v][i],
        [0, 255, 255, 510][i],
        [85, 0, 170, 85][i],
      ),
    ),
    edges: [
      [0, 1],
      [0, 2],
      [1, 3],
      [2, 3],
    ].map(([a, b]) => ({ id: a + "-" + b, source: "n" + a, target: "n" + b })),
  };
}
function Card({ data, selected }: NodeProps<N>) {
  return (
    <div className={"sg-card " + (selected ? "chosen" : "")}>
      <Handle type="target" position={Position.Left} />
      <small>
        {glyph[data.kind]}　{label(data.kind)}
      </small>
      <strong>{data.name}</strong>
      {data.done && <span>✓</span>}
      <Handle type="source" position={Position.Right} />
    </div>
  );
}
const types = { karta: Card };
function decode(s: string): Graph {
  if (s.length > 160000) throw Error();
  let a = JSON.parse(s);
  if (
    a.schema !== "kk.studio/1" ||
    !Array.isArray(a.nodes) ||
    !Array.isArray(a.edges) ||
    a.nodes.length > 128 ||
    a.edges.length > 1024
  )
    throw Error();
  let ids = new Set<string>();
  let nodes = a.nodes.map((n: N) => {
    if (
      !n ||
      typeof n.id !== "string" ||
      !/^[-\w]{1,60}$/.test(n.id) ||
      ids.has(n.id) ||
      typeof n.data?.name !== "string" ||
      n.data.name.length > 96 ||
      typeof n.data.done !== "boolean" ||
      !Number.isInteger(n.data.kind) ||
      !kinds[n.data.kind] ||
      ![n.position?.x, n.position?.y].every(
        (x) => Number.isFinite(x) && Math.abs(x) < 100000,
      )
    )
      throw Error();
    ids.add(n.id);
    return {
      ...node(n.id, n.data.name, n.data.kind, n.position.x, n.position.y),
      data: { name: n.data.name, kind: n.data.kind, done: n.data.done },
    };
  });
  let pairs = new Set();
  let edges = a.edges.map((e: Edge, i: number) => {
    let key = JSON.stringify([e.source, e.target]);
    if (
      !ids.has(e.source) ||
      !ids.has(e.target) ||
      e.source === e.target ||
      pairs.has(key)
    )
      throw Error();
    pairs.add(key);
    return { id: "e" + i, source: e.source, target: e.target };
  });
  return { nodes, edges };
}
function checks(g: Graph) {
  let seen = new Set<string>(),
    path = new Set<string>();
  function cycle(id: string): boolean {
    if (path.has(id)) return true;
    if (seen.has(id)) return false;
    path.add(id);
    if (g.edges.some((e) => e.source === id && cycle(e.target))) return true;
    path.delete(id);
    seen.add(id);
    return false;
  }
  if (g.nodes.some((n) => !n.data.name.trim()))
    return t("У узла нет названия", "A node needs a title");
  if (g.nodes.some((n) => cycle(n.id)))
    return t("Цикл зависимостей", "Dependency cycle");
  let reachable = new Set(
    g.nodes
      .filter((n) => n.data.kind === 0 || n.data.kind === 9)
      .map((n) => n.id),
  );
  for (let i = 0; i < g.nodes.length; i++)
    for (let e of g.edges) if (reachable.has(e.target)) reachable.add(e.source);
  return reachable.size !== g.nodes.length || !g.nodes.length
    ? t("Не все узлы ведут к цели", "Not every node leads to a goal")
    : "";
}
function Canvas() {
  let [g, G] = useState<Graph>(() => template(0)),
    [sel, S] = useState("n3"),
    [msg, M] = useState(""),
    [search, Q] = useState(""),
    [slot, V] = useState(0),
    [link, L] = useState(""),
    [inspect, I] = useState(false);
  let bond = useBondPlanner();
  let drafts = useRef(new Map<number, Graph>());
  let past = useRef<Graph[]>([]),
    future = useRef<Graph[]>([]),
    input = useRef<HTMLInputElement>(null);
  let rf = useReactFlow();
  const fit = () =>
    setTimeout(() => rf.fitView({ padding: 0.14, duration: 200 }), 50);
  function snapshot() {
    past.current = [...past.current.slice(-39), g];
    future.current = [];
  }
  function edit(v: Graph) {
    snapshot();
    G(v);
    M("");
  }
  function undo(back: boolean) {
    let [a, b] = back ? [past, future] : [future, past];
    let x = a.current.pop();
    if (x) {
      b.current.push(g);
      G(x);
    }
  }
  useEffect(() => {
    const on = (e: KeyboardEvent) => {
      if (
        (e.ctrlKey || e.metaKey) &&
        e.key.toLowerCase() === "z" &&
        !["INPUT", "TEXTAREA"].includes((e.target as HTMLElement).tagName)
      ) {
        e.preventDefault();
        undo(!e.shiftKey);
      }
    };
    window.addEventListener("keydown", on);
    return () => window.removeEventListener("keydown", on);
  }, [g]);
  let n = g.nodes.find((i) => i.id === sel);
  const replace = (data: Partial<Data>) =>
    edit({
      ...g,
      nodes: g.nodes.map((i) =>
        i.id === sel ? { ...i, data: { ...i.data, ...data } } : i,
      ),
    });
  const serial = () =>
    JSON.stringify({
      schema: "kk.studio/1",
      nodes: g.nodes.map(({ id, data, position }) => ({ id, data, position })),
      edges: g.edges.map(({ source, target }) => ({ source, target })),
    });
  const connect = (s: string, z: string) => {
    if (
      s &&
      z &&
      s !== z &&
      g.edges.length < 1024 &&
      !g.edges.some((e) => e.source === s && e.target === z)
    )
      edit({
        ...g,
        edges: [...g.edges, { id: crypto.randomUUID(), source: s, target: z }],
      });
  };
  let warning = checks(g);
  return (
    <section className="sg">
      <div className="sg-head">
        <div>
          <small>KARTA　/　STUDIO</small>
          <h1>{t("Атлас развития", "Progression atlas")}</h1>
        </div>
        <div>
          <button
            onClick={() => {
              try {
                localStorage.setItem("kk.studio.slot." + slot, serial());
                M(t("Черновик сохранён", "Draft saved"));
              } catch {
                M(t("Не удалось сохранить", "Save unavailable"));
              }
            }}
          >
            {t("Сохранить", "Save draft")}
          </button>
        </div>
      </div>
      <div className="sg-tools">
        <button
          className="sg-mobile"
          aria-expanded={inspect}
          onClick={() => I(!inspect)}
        >
          {t("Свойства", "Inspector")}
        </button>
        <select
          aria-label={t("План", "Plan")}
          value={slot}
          onChange={(e) => {
            let v = +e.target.value;
            drafts.current.set(slot, g);
            V(v);
            try {
              const raw = localStorage.getItem("kk.studio.slot." + v);
              G(drafts.current.get(v) ?? (raw ? decode(raw) : template(v)));
              past.current = [];
              future.current = [];
            } catch {
              edit(template(v));
              M(t("Черновик недоступен", "Draft unavailable"));
            }
            S("");
            fit();
          }}
        >
          {tracks
            .map(([ru, en]) => t(ru, en))
            .map((x, i) => (
              <option key={x} value={i}>
                {x}
              </option>
            ))}
        </select>
        <button
          onClick={() => {
            let id = crypto.randomUUID();
            if (g.nodes.length >= 128) return;
            let p = n?.position ?? { x: 0, y: 0 };
            edit({
              ...g,
              nodes: [
                ...g.nodes,
                node(id, t("Новая цель", "New goal"), 0, p.x + 54, p.y + 110),
              ],
            });
            S(id);
            I(true);
            fit();
          }}
        >
          ＋ {t("Узел", "Node")}
        </button>
        <button aria-label="Undo" onClick={() => undo(true)}>
          ↶
        </button>
        <button aria-label="Redo" onClick={() => undo(false)}>
          ↷
        </button>
        {g.nodes.filter((a) => a.selected).length > 1 && (
          <button
            onClick={() => {
              let a = g.nodes.filter((v) => v.selected);
              if (a.length + g.edges.length > 1024 || g.nodes.length >= 128)
                return;
              let id = crypto.randomUUID();
              let group = node(
                id,
                t("Группа целей", "Goal group"),
                9,
                Math.max(...a.map((v) => v.position.x)) + 240,
                Math.min(...a.map((v) => v.position.y)),
              );
              edit({
                nodes: [...g.nodes, group],
                edges: [
                  ...g.edges,
                  ...a.map((v) => ({
                    id: crypto.randomUUID(),
                    source: v.id,
                    target: id,
                  })),
                ],
              });
              S(id);
              I(true);
              fit();
            }}
          >
            {t("Сгруппировать", "Group goals")}
          </button>
        )}
        <button
          onClick={() => {
            let d = new Map<string, number>();
            if (warning === t("Цикл зависимостей", "Dependency cycle")) return;
            for (let i = 0; i < g.nodes.length; i++)
              for (const e of g.edges)
                d.set(
                  e.target,
                  Math.max(d.get(e.target) || 0, (d.get(e.source) || 0) + 1),
                );
            let rows = new Map<number, number>();
            edit({
              ...g,
              nodes: g.nodes.map((a) => {
                let k = d.get(a.id) || 0,
                  r = rows.get(k) || 0;
                rows.set(k, r + 1);
                return { ...a, position: { x: k * 260, y: r * 125 } };
              }),
            });
            fit();
          }}
        >
          {t("Выровнять", "Arrange")}
        </button>
      </div>
      <div className="sg-work">
        <div className="sg-stage">
          <ReactFlow
            nodes={g.nodes}
            edges={g.edges}
            nodeTypes={types}
            fitView
            minZoom={0.12}
            maxZoom={2.5}
            colorMode="dark"
            onNodeClick={(_, v) => {
              S(v.id);
              I(true);
            }}
            onNodeDragStart={snapshot}
            onNodesChange={(c) =>
              G((old) => ({
                ...old,
                nodes: applyNodeChanges(c, old.nodes),
                edges: old.edges.filter(
                  (e) =>
                    !c.some(
                      (q) =>
                        q.type === "remove" &&
                        (q.id === e.source || q.id === e.target),
                    ),
                ),
              }))
            }
            onEdgesChange={(c) =>
              G((old) => ({ ...old, edges: applyEdgeChanges(c, old.edges) }))
            }
            onConnect={(v) => connect(v.source, v.target)}
            onBeforeDelete={async () => {
              snapshot();
              return true;
            }}
          >
            <Background color="#4d425c" gap={21} />
            <Controls showInteractive={false} />
            <MiniMap
              pannable
              zoomable
              nodeColor="#a985e1"
              maskColor="#111018aa"
            />
          </ReactFlow>
        </div>
        <section className={"sg-inspector " + (inspect ? "sg-open" : "")}>
          <div className="sg-inspector-title">
            <small>{t("ИНСПЕКТОР", "INSPECTOR")}</small>
            <button
              className="sg-mobile"
              aria-label={t("Закрыть", "Close")}
              onClick={() => I(false)}
            >
              ×
            </button>
          </div>
          <input
            placeholder={t("Найти узел…", "Find node…")}
            aria-label={t("Поиск узлов", "Node search")}
            value={search}
            onChange={(e) => Q(e.target.value)}
          />
          {search &&
            g.nodes
              .filter((a) =>
                a.data.name.toLowerCase().includes(search.toLowerCase()),
              )
              .map((a) => (
                <button
                  key={a.id}
                  onClick={() => {
                    S(a.id);
                    Q("");
                    rf.setCenter(a.position.x + 85, a.position.y + 35, {
                      zoom: 1,
                    });
                  }}
                >
                  {a.data.name}
                </button>
              ))}
          {n && (
            <>
              <h2>{n.data.name}</h2>
              <label>
                {t("Название", "Name")}
                <input
                  maxLength={96}
                  value={n.data.name}
                  onChange={(e) => replace({ name: e.target.value })}
                />
              </label>
              <label>
                {t("Тип", "Type")}
                <select
                  value={n.data.kind}
                  onChange={(e) => replace({ kind: +e.target.value })}
                >
                  {kinds.map((_, i) => (
                    <option key={i} value={i}>
                      {label(i)}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                <input
                  type="checkbox"
                  checked={n.data.done}
                  onChange={(e) => replace({ done: e.target.checked })}
                />{" "}
                {t("Выполнено", "Completed")}
              </label>
              <label>
                {t("Предшественник", "Prerequisite")}
                <select value={link} onChange={(e) => L(e.target.value)}>
                  <option value="">…</option>
                  {g.nodes
                    .filter((a) => a.id !== sel)
                    .map((a) => (
                      <option key={a.id} value={a.id}>
                        {a.data.name}
                      </option>
                    ))}
                </select>
              </label>
              <button
                onClick={() => {
                  connect(link, sel);
                  L("");
                }}
              >
                {t("Связать", "Connect")}
              </button>
              {g.edges
                .filter((e) => e.target === sel)
                .map((e) => (
                  <button
                    key={e.id}
                    onClick={() =>
                      edit({
                        ...g,
                        edges: g.edges.filter((i) => i.id !== e.id),
                      })
                    }
                  >
                    ×　{g.nodes.find((i) => i.id === e.source)?.data.name}
                  </button>
                ))}
              <button
                onClick={() => {
                  edit({
                    nodes: g.nodes.filter((a) => a.id !== sel),
                    edges: g.edges.filter(
                      (e) => e.source !== sel && e.target !== sel,
                    ),
                  });
                  S("");
                }}
              >
                {t("Удалить узел", "Delete node")}
              </button>
            </>
          )}
        </section>
      </div>
      <footer>
        <span role="status">
          {msg && <span>{msg} · </span>}
          {warning ||
            t("✓ Все ветви ведут к цели", "✓ All paths lead to a goal")}
        </span>
        <button
          onClick={() => {
            try {
              edit(
                decode(localStorage.getItem("kk.studio.slot." + slot) || ""),
              );
              fit();
            } catch {
              M(t("Нет сохранённого черновика", "No saved draft"));
            }
          }}
        >
          {t("Восстановить", "Restore")}
        </button>
        <button onClick={() => input.current?.click()}>
          {t("Импорт", "Import")}
        </button>
        <input
          hidden
          ref={input}
          type="file"
          accept=".json"
          onChange={async (e) => {
            let f = e.target.files?.[0];
            e.target.value = "";
            if (!f) return;
            try {
              if (f.size > 160000) throw Error();
              edit(decode(await f.text()));
              fit();
            } catch {
              M(t("Файл не принят", "Invalid studio file"));
            }
          }}
        />
        <button
          onClick={() => {
            const u = URL.createObjectURL(
              new Blob([serial()], { type: "application/json" }),
            );
            let a = document.createElement("a");
            a.href = u;
            a.download = "karta-plan.json";
            a.click();
            setTimeout(() => URL.revokeObjectURL(u), 1000);
          }}
        >
          {t("Экспорт", "Export")}
        </button>
      </footer>
      <details>
        <summary>
          {t(
            "Дополнительно: бюджет ресурсов и импорт вех Bees",
            "Advanced: resource budgets and Bees milestone import",
          )}
        </summary>
        <ProgressionAdvanced />
      </details>
      <details>
        <summary>
          {t("Посчитать Bond и лакомства", "Calculate bond and treats")}
        </summary>
        <BondPanel planner={bond} builderLevels={[]} fmt={String} />
      </details>
    </section>
  );
}
export function ProgressionPreviewPanel() {
  return (
    <ReactFlowProvider>
      <Canvas />
    </ReactFlowProvider>
  );
}
