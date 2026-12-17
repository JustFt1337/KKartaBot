import { imageFor } from "./assets";
import { useState, CSSProperties } from "react";
import {
  bees,
  stockNames,
  bond,
  recipe,
  mutations,
  compatibleGear,
  coordinates,
  rarityFill,
  assetByKey,
} from "../generated/rules";
import { t, Picker } from "./ui";
import type { User } from "./api";
type Cell = {
  type: number;
  level: number;
  gift: boolean;
  mutation: string;
  value: number;
  equip: string;
};
const empty = (): Cell => ({
  type: bees.indexOf("Basic"),
  level: 1,
  gift: false,
  mutation: "",
  value: 0,
  equip: "",
});
function Num({
  label,
  value,
  update,
  min = 0,
  max = 1e12,
}: {
  label: string;
  value: number;
  update: (x: number) => void;
  min?: number;
  max?: number;
}) {
  return (
    <label>
      {label}
      <input
        type="number"
        min={min}
        max={max}
        value={value}
        onChange={(e) =>
          update(Math.max(min, Math.min(max, Math.trunc(+e.target.value))))
        }
      />
    </label>
  );
}
export function Games({ page, user }: { page: string; user: User | null }) {
  const [cells, set] = useState(() => Array.from({ length: 50 }, empty)),
    [i, choose] = useState(0);
  const [groups, group] = useState([[1, 2, 1]]),
    [bonus, boost] = useState(0),
    [treats, buy] = useState(0);
  const [product, pick] = useState("Glue"),
    [amount, order] = useState(1),
    [queue, wait] = useState(0),
    [stock, store] = useState<number[]>(Array(18).fill(0)),
    [skip, exclude] = useState<number[]>([]);
  const fmt = (n: number) =>
    n.toLocaleString(
      user?.appearance && user.appearance.numbers !== "auto"
        ? user.appearance.numbers
        : t("ru", "en"),
    );
  if (page === "rank" || page === "player")
    return (
      <section>
        <h1>Leaderboards · Player Profile</h1>
        <p>
          {t(
            "Сбор рейтингов запланирован. Пример доступен в отдельной демосборке.",
            "Rankings are planned. See the separate demo build for sample data.",
          )}
        </p>
      </section>
    );
  if (page === "bond") {
    const total = groups.reduce(
      (s, [from, to, n]) =>
        s +
        n *
          Math.ceil(
            (Math.max(0, bond[to - 1] - bond[from - 1]) * 10) / (100 + bonus),
          ),
      0,
    );
    return (
      <>
        <h1>Bond Calculator</h1>
        <section>
          <button
            onClick={() =>
              group(
                [...new Set(cells.map((c) => c.level))].map((l) => [
                  l,
                  Math.min(22, l + 1),
                  cells.filter((c) => c.level === l).length,
                ]),
              )
            }
          >
            Hive Builder → Bond
          </button>
          {groups.map((g, j) => (
            <div className="line wrap" key={j}>
              {g.map((n, k) => (
                <Num
                  key={k}
                  label={
                    [t("От", "From"), t("До", "To"), t("Пчёлы", "Bees")][k]
                  }
                  value={n}
                  min={1}
                  max={k === 2 ? 50 : 22}
                  update={(v) =>
                    group(
                      groups.map((row, l) =>
                        l === j ? row.map((a, b) => (b === k ? v : a)) : row,
                      ),
                    )
                  }
                />
              ))}
              <button
                aria-label="Remove"
                onClick={() => group(groups.filter((_, k) => k !== j))}
              >
                ×
              </button>
            </div>
          ))}
          <button onClick={() => group([...groups, [1, 2, 1]])}>
            + {t("Группа", "Group")}
          </button>
          <Num label="Bond bonus, %" value={bonus} max={1000} update={boost} />
          <Num label="Treat inventory" value={treats} update={buy} />
          {groups.some(([a, b]) => a > b) ||
          groups.reduce((s, g) => s + g[2], 0) > 50 ? (
            <p>
              {t(
                "Проверьте уровни и лимит 50 пчёл",
                "Check levels and the 50 bee limit",
              )}
            </p>
          ) : (
            <h2>
              Treats · {fmt(total)} · {t("Купить", "Buy")}{" "}
              {fmt(Math.max(0, total - treats))}
            </h2>
          )}
        </section>
      </>
    );
  }
  if (page === "recipe") {
    const recipes: Record<string, Record<string, number>> = recipe;
    const index = [...stockNames, "Glue", "Blue Extract"].indexOf(product);
    const need = Math.max(0, amount - stock[index] - queue);
    let minutes = product === "Gumdrops" ? 0 : need * 5;
    const inventory = (j: number) => (
      <Num
        label={t("Запас", "Owned")}
        value={stock[j]}
        update={(v) => store(stock.map((n, k) => (k === j ? v : n)))}
      />
    );
    function tree(name: string, n: number): React.ReactNode {
      return Object.entries(recipes[name]).map(([id, count]) => {
        const j = +id,
          item = stockNames[j],
          diff = Math.max(0, n * count - stock[j]),
          omit = skip.includes(j),
          nested = !omit && recipes[item] && diff > 0;
        if (nested) minutes += diff * 5;
        return (
          <section key={id}>
            <div className="line spread">
              <h3>{item}</h3>
              <button
                onClick={() =>
                  exclude(omit ? skip.filter((x) => x !== j) : [...skip, j])
                }
              >
                {omit ? t("Вернуть", "Include") : t("Исключить", "Exclude")}
              </button>
            </div>
            {!omit && (
              <>
                {inventory(j)}
                <p>
                  {t("Нужно", "Needed")} {fmt(n * count)} ·{" "}
                  {t("Не хватает", "Missing")} {fmt(diff)}
                </p>
                {nested && tree(item, diff)}
              </>
            )}
          </section>
        );
      });
    }
    const rows = tree(product, need);
    return (
      <>
        <h1>Recipe Calculator</h1>
        <div className="split">
          <section>
            <Picker
              title={t("Предмет", "Item")}
              value={product}
              change={pick}
              options={Object.keys(recipes)}
            />
            <Num
              label={t("Количество", "Quantity")}
              value={amount}
              update={order}
            />
            {inventory(index)}
            <Num label={t("В очереди", "Queued")} value={queue} update={wait} />
            <h2>Blender · {fmt(minutes)} min</h2>
          </section>
          <div>{rows}</div>
        </div>
      </>
    );
  }
  const c = cells[i],
    none = t("Нет", "None"),
    rule = mutations.find((m) => m.key === c.mutation),
    equipment = compatibleGear(c, cells);
  function edit(d: Partial<Cell>) {
    const next = { ...c, ...d };
    const trial = cells.map((a, j) => (j === i ? next : a));
    if (
      next.equip &&
      (next.mutation !== c.mutation ||
        next.value !== c.value ||
        !compatibleGear(next, trial).some((x) => x.name === next.equip))
    ) {
      if (
        !confirm(
          t(
            "Изменение снимет предмет. Продолжить?",
            "Unequip item and continue?",
          ),
        )
      )
        return;
      next.equip = "";
    }
    set(trial);
  }
  const count = (b: string) => cells.filter((a) => bees[a.type] === b).length;
  const focus =
    count("Music") + Number(!!count("Looker")) + Number(!!count("Commander"));
  return (
    <>
      <h1>Hive {page === "builder" ? "Builder" : "Advisor"}</h1>
      <p>
        {t(
          "Локальный черновик. Обновление страницы сбросит изменения.",
          "Local draft. Reloading clears your changes.",
        )}
      </p>
      <div className="split">
        <section className="hiveboard">
          <div className="comb">
            {cells.map((a, j) => {
              const { key, left, top } = coordinates(a, j),
                name = bees[a.type],
                meta = assetByKey.get("bee:" + name + " Bee")!.meta;
              return (
                <button
                  key={key}
                  aria-label={key + " " + name}
                  aria-pressed={i === j}
                  className={"cell " + (a.gift ? "gift" : "")}
                  style={
                    {
                      left: (left / 452) * 100 + "%",
                      top: (top / 1023) * 100 + "%",
                      "--fill":
                        rarityFill[meta.rarity as keyof typeof rarityFill],
                      "--number":
                        mutations.find((m) => m.key === a.mutation)?.color ||
                        "white",
                    } as CSSProperties
                  }
                  onClick={() => {
                    choose(j);
                    if (innerWidth < 680)
                      document.getElementById("editor")?.scrollIntoView();
                  }}
                >
                  <span className="rim">
                    <span className="plate">
                      {imageFor("bee:" + name + " Bee") ? (
                        <img
                          src={imageFor("bee:" + name + " Bee")}
                          alt={name}
                        />
                      ) : (
                        <b>{name.slice(0, 3)}</b>
                      )}
                    </span>
                  </span>
                  <em>{a.level}</em>
                  {a.equip && <span className="gear">◆</span>}
                </button>
              );
            })}
          </div>
        </section>
        <section id="editor">
          <h2>
            {coordinates(c, i).key} · {bees[c.type]} Bee
          </h2>
          {page === "builder" ? (
            <>
              <Picker
                title="Bee"
                options={bees}
                value={bees[c.type]}
                change={(x) => edit({ type: bees.indexOf(x) })}
              />
              <Num
                label={t("Уровень", "Level")}
                min={1}
                max={22}
                value={c.level}
                update={(level) => edit({ level })}
              />
              <label>
                <input
                  type="checkbox"
                  checked={c.gift}
                  onChange={(e) => edit({ gift: e.target.checked })}
                />
                Gifted
              </label>
              <Picker
                title={t("Мутация", "Mutation")}
                options={[none, ...mutations.map((m) => m.name)]}
                value={rule?.name || none}
                change={(x) => {
                  const m = mutations.find((v) => v.name === x);
                  if (m !== rule)
                    edit({
                      mutation: m?.key || "",
                      value: m?.values(c.level, bees[c.type])[0] || 0,
                    });
                }}
              />
              {rule && (
                <Picker
                  title={t("Величина", "Value") + " " + rule.unit}
                  options={rule.values(c.level, bees[c.type]).map(String)}
                  value={String(c.value)}
                  change={(x) => edit({ value: +x })}
                />
              )}
              <Picker
                title="Beequip"
                options={[none, ...equipment.map((x) => x.name)]}
                value={c.equip || none}
                change={(x) => edit({ equip: x === none ? "" : x })}
              />
              <a href="/#advisor">Hive Advisor →</a>
            </>
          ) : (
            <>
              <h2>Focus · {focus} / 3</h2>
              <p>
                {t(
                  "Учитывается каждая Music и по одной Looker и Commander. Без Beequips.",
                  "Counts every Music and one Looker and Commander. Excludes Beequips.",
                )}
              </p>
              <a href="/#builder">Hive Builder</a>
            </>
          )}
          <h3>Gifted · {cells.filter((a) => a.gift).length} / 50</h3>
          {bees.filter(count).map((b) => (
            <p key={b}>
              {b} · {count(b)}
            </p>
          ))}
          <a href="/#bond">Bond Calculator →</a>
        </section>
      </div>
    </>
  );
}
