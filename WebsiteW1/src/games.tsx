import { Picture } from "./picture";
import { Rankings } from "./ranks";
import { Icon, Modal } from "./ui";
import { sample, demoStock } from "../generated/rules";
import { itemKey, imageFor } from "./assets";
import { useEffect, useState, CSSProperties } from "react";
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
  const [cells, set] = useState<Cell[]>(sample),
    [i, choose] = useState(0);
  const [groups, group] = useState([
      [15, 16, 25],
      [16, 17, 15],
    ]),
    [bonus, boost] = useState(0),
    [treats, buy] = useState(0);
  const [product, pick] = useState("Enzymes"),
    [amount, order] = useState(1000),
    [queue, wait] = useState(8),
    [stock, store] = useState<number[]>([...demoStock, 0, 0]),
    [skip, exclude] = useState<number[]>([]);
  const fmt = (n: number) =>
    n.toLocaleString(
      user?.appearance && user.appearance.numbers !== "auto"
        ? user.appearance.numbers
        : t("ru", "en"),
    );
  const [pending, confirmEdit] = useState<Cell[] | null>(null);
  useEffect(() => {
    const hint = document.createElement("div");
    hint.popover = "manual";
    hint.setAttribute("role", "tooltip");
    document.body.append(hint);
    const controller = new AbortController(),
      signal = controller.signal;
    const hideHint = () => hint.hidePopover?.();
    const showHint = (e: Event) => {
      const cell = (e.target as Element).closest<HTMLElement>("[data-hint]");
      if (
        !cell ||
        (e.type === "focusin" && !cell.matches(":focus-visible")) ||
        (e as PointerEvent).pointerType === "touch" ||
        document.querySelector("dialog[open]") ||
        !hint.showPopover
      )
        return;
      hint.textContent = cell.dataset.hint || "";
      hint.showPopover();
      const r = cell.getBoundingClientRect();
      hint.style.left =
        Math.max(
          8,
          Math.min(
            innerWidth - hint.offsetWidth - 8,
            r.left + (r.width - hint.offsetWidth) / 2,
          ),
        ) + "px";
      hint.style.top =
        (r.top > hint.offsetHeight + 12
          ? r.top - hint.offsetHeight - 6
          : r.bottom + 6) + "px";
    };
    for (const name of ["pointerover", "focusin"])
      document.addEventListener(name, showHint, { signal });
    for (const name of ["pointerout", "focusout", "pointerdown", "scroll"])
      document.addEventListener(name, hideHint, { signal, capture: true });
    document.addEventListener(
      "keydown",
      (e) => {
        if (e.key === "Escape") hideHint();
      },
      { signal },
    );
    return () => {
      controller.abort();
      hint.remove();
    };
  }, [page]);
  if (page === "rank" || page === "player")
    return <Rankings detail={page === "player"} />;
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
        <div className="line spread heading">
          <h1>{t("Прокачка улья", "Bond calculator")}</h1>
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
            {t("Из Hive Builder", "Use builder")}
          </button>
        </div>
        <div className="split">
          <section>
            <h2>{t("Группы пчёл", "Bee groups")}</h2>
            {groups.map((g, j) => (
              <div className="line row" key={j}>
                {g.map((n, k) => (
                  <Num
                    key={k}
                    label={
                      [t("С", "From"), t("До", "To"), t("Пчёлы", "Bees")][k]
                    }
                    value={n}
                    min={k === 1 ? g[0] : 1}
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
                  className="bare"
                  aria-label="Remove"
                  onClick={() => group(groups.filter((_, k) => k !== j))}
                >
                  <Icon id="close" />
                </button>
              </div>
            ))}
            <button onClick={() => group([...groups, [1, 2, 1]])}>
              <Icon id="plus" />
              {t("Группа", "Group")}
            </button>
            <Num
              label="Bond bonus, %"
              value={bonus}
              max={1000}
              update={boost}
            />
            <Num label="Treat inventory" value={treats} update={buy} />
          </section>
          <section>
            {" "}
            {groups.some(([a, b]) => a > b) ||
            groups.reduce((s, g) => s + g[2], 0) > 50 ? (
              <p>
                {t(
                  "Проверьте уровни и лимит 50 пчёл",
                  "Check levels and the 50 bee limit",
                )}
              </p>
            ) : (
              <>
                <div className="line">
                  <Picture id="item:Treat" size={48} />
                  <h2>Treats</h2>
                </div>
                <p>{t("Всего нужно", "Total needed")}</p>
                <strong>{fmt(total)}</strong>
                <p>{t("Осталось купить", "To buy")}</p>
                <strong>{fmt(Math.max(0, total - treats))}</strong>
                <p>
                  {t(
                    "Полные уровни, без частичного прогресса. Проверьте размер улья и порядок уровней.",
                    "Full levels only. Check group size and level order.",
                  )}
                </p>
                <a className="primary" href="/#recipe">
                  {t("К рецептам →", "Recipes →")}
                </a>
              </>
            )}
          </section>
        </div>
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
    function tree(name: string, n: number, indent = false): React.ReactNode {
      return Object.entries(recipes[name]).map(([id, count]) => {
        const j = +id,
          item = stockNames[j],
          diff = Math.max(0, n * count - stock[j]),
          omit = skip.includes(j),
          nested = !omit && recipes[item] && diff > 0;
        if (nested) minutes += diff * 5;
        return (
          <div className={"ingredient " + (indent ? "indent" : "")} key={id}>
            <div className="line spread">
              <Picture id={itemKey(j)} size={32} />
              <b>{item}</b>
              <button
                className="bare"
                onClick={() =>
                  exclude(omit ? skip.filter((x) => x !== j) : [...skip, j])
                }
              >
                {omit ? t("Вернуть", "Include") : t("Исключить", "Exclude")}
              </button>
            </div>
            {!omit && (
              <>
                <div className="line spread">
                  {inventory(j)}
                  <div>
                    <small>{t("Нужно", "Needed")}</small>
                    <h3>{fmt(n * count)}</h3>
                  </div>
                  <div>
                    <small>{t("Не хватает", "Missing")}</small>
                    <h3 className={diff ? "loss" : "rate"}>{fmt(diff)}</h3>
                  </div>
                </div>
                {nested && (
                  <details open>
                    <summary>{t("Рецепт", "Recipe")}</summary>
                    {tree(item, diff, true)}
                  </details>
                )}
              </>
            )}
          </div>
        );
      });
    }
    const rows = tree(product, need);
    return (
      <>
        <div className="line spread heading">
          <h1>{t("Расчёт рецепта", "Recipe calculator")}</h1>
        </div>
        <div className="split">
          <section>
            <h2>{t("Предмет", "Item")}</h2>
            <Picker
              title="Recipe"
              value={product}
              change={(v) => {
                pick(v);
                wait(0);
                exclude([]);
              }}
              options={Object.keys(recipes)}
              info={Object.keys(recipes).map((x) => ({
                icon: <Picture id={"item:" + x} size={32} />,
              }))}
            />
            <Num
              label={t("Цель", "Target")}
              value={amount}
              min={1}
              max={1000000}
              update={order}
            />
            <Num
              label={t("В инвентаре", "In stock")}
              value={stock[index]}
              update={(v) => store(stock.map((n, k) => (k === index ? v : n)))}
            />
            <Num label="Blender" value={queue} update={wait} />
            <div className="line wrap">
              <button
                onClick={() => {
                  store(stock.map(() => 0));
                  wait(0);
                }}
              >
                {t("Очистить", "Clear")}
              </button>
              <button onClick={() => store([...demoStock, 0, 0])}>
                {t("Демоинвентарь", "Demo stock")}
              </button>
            </div>
          </section>
          <section>
            <Picture id={"item:" + product} size={48} />
            <h2>
              {product} × {need}
            </h2>
            <p>
              Blender · {Math.floor(minutes / 60)} h {minutes % 60} min
            </p>
            {rows}
          </section>
        </div>
        <p>
          {t(
            "Время новых заказов без ускорений и текущей очереди.",
            "New orders only, excluding boosts and current queue.",
          )}
        </p>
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
      next.equip = "";
      confirmEdit(trial);
      return;
    }
    set(trial);
  }
  const count = (b: string) => cells.filter((a) => bees[a.type] === b).length;
  const focus =
    count("Music") + Number(!!count("Looker")) + Number(!!count("Commander"));
  const name = bees[c.type],
    meta = assetByKey.get("bee:" + name + " Bee")!.meta,
    values = rule?.values(c.level, name) || [];
  const portrait = (x: string, size: number) => (
    <Picture id={"bee3d:" + x + " Bee"} size={size} />
  );
  const builder = page === "builder";
  return (
    <>
      <svg width="0" height="0" aria-hidden style={{ position: "absolute" }}>
        <defs>
          {Object.entries({
            Red: [234, 75, 71],
            Blue: [91, 159, 237],
            White: [27, 42, 53],
          }).map(([team, [r, g, b]]) => (
            <filter
              key={team}
              id={"team" + team}
              colorInterpolationFilters="sRGB"
            >
              <feColorMatrix
                type="matrix"
                values={
                  r / 255 +
                  " 0 0 0 0 0 " +
                  g / 255 +
                  " 0 0 0 0 0 " +
                  b / 255 +
                  " 0 0 0 0 0 1 0"
                }
              />
            </filter>
          ))}
        </defs>
      </svg>
      <div className="line spread heading">
        <h1>Hive {builder ? "Builder" : "Advisor"}</h1>
        <button
          onClick={() => {
            set(sample());
            choose(0);
          }}
        >
          {t("Загрузить демо", "Load demo")}
        </button>
      </div>
      <div className="split">
        <section className="hiveboard">
          <div className="comb">
            {cells.map((a, j) => {
              const { key, left, top } = coordinates(a, j),
                bee = bees[a.type],
                id = "bee:" + bee + " Bee",
                meta = assetByKey.get(id)!.meta,
                m = mutations.find((x) => x.key === a.mutation);
              const label = [
                key,
                bee + " Bee",
                "Lv. " + a.level,
                a.gift && "Gifted",
                m && m.name + " +" + a.value + m.unit,
                a.equip,
              ]
                .filter(Boolean)
                .join(" · ");
              return (
                <button
                  type="button"
                  key={key}
                  data-cell={key}
                  data-hint={label}
                  aria-label={label}
                  aria-pressed={i === j}
                  className={"cell " + (a.gift ? "gift" : "")}
                  style={
                    {
                      left: (left / 452) * 100 + "%",
                      top: (top / 1023) * 100 + "%",
                      "--fill":
                        rarityFill[meta.rarity as keyof typeof rarityFill],
                      "--number": m?.color || "#fff",
                    } as CSSProperties
                  }
                  onClick={() => {
                    choose(j);
                    requestAnimationFrame(() => {
                      const panel = document.getElementById("editor");
                      if (!panel) return;
                      panel.focus({ preventScroll: true });
                      const r = panel.getBoundingClientRect();
                      if (r.bottom > innerHeight || r.top < 0)
                        panel.scrollIntoView({ block: "start" });
                    });
                  }}
                >
                  <span className="rim">
                    <span className="plate">
                      {imageFor(id) ? (
                        <span
                          className="outline"
                          style={{
                            filter: ["Looker", "Carpenter"].includes(bee)
                              ? "none"
                              : "url(#team" + meta.color + ")",
                          }}
                        >
                          <Picture id={id} size={90} />
                        </span>
                      ) : (
                        <b>{bee.slice(0, 3)}</b>
                      )}
                    </span>
                  </span>
                  <em>{a.level}</em>
                  {a.equip && (
                    <span className="gear">
                      <Picture id={"beequip:" + a.equip} size={25} />
                    </span>
                  )}
                </button>
              );
            })}
          </div>
        </section>
        <section className="inspect" id="editor" tabIndex={-1}>
          <div className="line inspector">
            {portrait(name, 76)}
            <div>
              <h2>
                {name} Bee · {coordinates(c, i).key}
              </h2>
              <small>
                {meta.rarity} · {meta.color} · Lv. {c.level}
              </small>
            </div>
          </div>
          {c.gift && <p>Gifted · {meta.giftedBonus}</p>}
          {builder ? (
            <>
              <Picker
                title="Bee"
                options={bees}
                value={name}
                change={(_, type) => edit({ type })}
                info={bees.map((x) => {
                  const m = assetByKey.get("bee:" + x + " Bee")!.meta;
                  return {
                    rarity: m.rarity,
                    color: m.color,
                    icon: portrait(x, 34),
                    detail: m.rarity + " · " + m.color,
                  };
                })}
              />
              <p>{t("Уровень", "Level")}</p>
              <Picker
                title="Level"
                options={bond.map((_, j) => String(j + 1))}
                value={String(c.level)}
                change={(x) => edit({ level: +x })}
              />
              <label className="gift-control">
                <input
                  type="checkbox"
                  checked={c.gift}
                  onChange={(e) => edit({ gift: e.target.checked })}
                />{" "}
                Gifted
              </label>
              <p>{t("Мутация", "Mutation")}</p>
              <Picker
                title="Mutation"
                options={[none, ...mutations.map((x) => x.name)]}
                value={rule?.name || none}
                change={(_, j) => {
                  const m = mutations[j - 1];
                  if (m !== rule)
                    edit({
                      mutation: m?.key || "",
                      value: m?.values(c.level, name)[0] || 0,
                    });
                }}
                info={[
                  {},
                  ...mutations.map((m) => ({
                    icon: (
                      <i className="swatch" style={{ background: m.color }} />
                    ),
                    detail:
                      "+" +
                      m.min +
                      m.unit +
                      " … +" +
                      m.values(c.level, name).at(-1) +
                      m.unit,
                  })),
                ]}
              />
              {rule && (
                <>
                  <p>
                    {values.includes(c.value)
                      ? t("Величина", "Value")
                      : t("Сохранено", "Stored") + " · +" + c.value + rule.unit}
                  </p>
                  <Picker
                    title="Value"
                    options={values.map((v) => "+" + v + rule.unit)}
                    value={
                      values.includes(c.value) ? "+" + c.value + rule.unit : ""
                    }
                    change={(_, j) => edit({ value: values[j] })}
                  />
                </>
              )}
              <p>Beequip · {equipment.length}</p>
              <Picker
                title="Beequip"
                value={c.equip || none}
                options={[none, ...equipment.map((g) => g.name)]}
                change={(x) => edit({ equip: x === none ? "" : x })}
                info={[
                  {},
                  ...equipment.map((g) => ({
                    icon: <Picture id={"beequip:" + g.name} size={30} />,
                    detail: g.requirements,
                  })),
                ]}
              />
              {!equipment.length && (
                <p>
                  {t(
                    "Нет подходящих предметов. Проверьте уровень и лимиты.",
                    "No compatible items. Check level and limits.",
                  )}
                </p>
              )}
              <a className="primary" href="/#advisor">
                Hive Advisor →
              </a>
            </>
          ) : (
            <>
              <h2>Blue Hive · Focus</h2>
              <p>{t("Источники по составу", "Composition sources")}</p>
              <strong>{focus} · Focus</strong>
              <p>
                {t(
                  "Правило BSS Optimizer учитывает каждую Music и по одной Looker и Commander. Дополнительные источники от Beequips не учтены.",
                  "BSS Optimizer counts every Music and one each of Looker and Commander. Extra beequip sources are excluded.",
                )}
              </p>
              <p>
                {focus < 3
                  ? t(
                      "После Pop Star приоритет высокий. Проверьте возможность добавить Music до трёх источников.",
                      "After Pop Star prioritize reaching three sources with Music.",
                    )
                  : t(
                      "Порог 3 достигнут. Реальный uptime нужен для оценки покрытия.",
                      "Threshold of 3 reached. Coverage needs observed uptime.",
                    )}
              </p>
              <div className="line spread row">
                <b>Gifted</b>
                {cells.filter((a) => a.gift).length} / {cells.length}
              </div>
              <p>
                {t(
                  "SSA и экипировка не указаны. Для выбора стадии укажите Pop Star в полной версии.",
                  "SSA and gear unknown. Stage requires Pop Star information in the full version.",
                )}
              </p>
              <a className="primary" href="/#builder">
                {t("Изменить улей", "Edit hive")}
              </a>
            </>
          )}
        </section>
      </div>
      <section>
        <div className="line spread">
          <h2>{t("Состав", "Composition")}</h2>
          <a href="/#bond">{t("Расчёт прокачки →", "Bond calculator →")}</a>
        </div>
        {bees.filter(count).map((x) => (
          <div key={x} className="line row">
            {portrait(x, 25)}
            {x} Bee
            <span className="grow" />× {count(x)}
          </div>
        ))}
      </section>
      {pending && (
        <Modal title={c.equip} close={() => confirmEdit(null)}>
          <h2>{c.equip}</h2>
          <p>
            {t(
              "Изменение снимет предмет. Продолжить?",
              "Unequip item and continue?",
            )}
          </p>
          <div className="line wrap">
            <button onClick={() => confirmEdit(null)}>
              {t("Отмена", "Cancel")}
            </button>
            <button
              className="primary"
              onClick={() => {
                set(pending);
                confirmEdit(null);
              }}
            >
              {t("Снять", "Unequip")}
            </button>
          </div>
        </Modal>
      )}
    </>
  );
}
