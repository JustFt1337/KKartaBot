import { useState } from "react";
import { recipe, stockNames } from "../../generated/rules";
import { fromKartaCatalog, planCraft } from "../craftPlan";
import { blenderCatalog } from "../blenderCatalog";
import { available, equipmentCatalog } from "./equipment";
import { t } from "../ui";
type Stock = Record<string, string | null>;
type Reserve = Record<string, string>;
const recipes = blenderCatalog(fromKartaCatalog(stockNames, recipe));
const resources = [
  ...new Set([
    "Treat",
    "Royal Jelly",
    "Honey",
    ...[...recipes.values()].flatMap((r) =>
      r.ingredients.map(([name]) => name),
    ),
  ]),
].sort();
// A combined bill shares stock between every recipe before rounding subassemblies.
// Unknown stock cannot produce presented shortages: show gross demand instead.
export function EquipmentCraftBill({
  items,
  stock,
  reserve,
  queue = {},
}: {
  items: string[];
  stock: Stock;
  reserve: Reserve;
  queue?: Reserve;
}) {
  const targets = items
    .filter((x) => equipmentCatalog.some((e) => e.id === x))
    .map((item) => ({ item, quantity: 1 }));
  const gross = planCraft(recipes, targets, new Map(), new Map());
  if (!gross.ok) return null;
  const inputs = new Map<string, number>(),
    pending = new Map<string, number>(),
    unknown = new Set<string>();
  for (const line of gross.lines) {
    if (targets.some((g) => g.item === line.item)) continue;
    const val = available(stock[line.item], reserve[line.item]);
    if (val === null) unknown.add(line.item);
    else
      inputs.set(line.item, Number(val < line.required ? val : line.required));
    const queued = available(queue[line.item] ?? "0");
    if (queued !== null && queued > 0n && recipes.has(line.item))
      pending.set(
        line.item,
        Number(queued < line.required ? queued : line.required),
      );
  }
  const result = planCraft(recipes, targets, inputs, pending);
  if (!result.ok) return null;
  const partial = result.lines.some(
    (x) => x.required > x.fromQueue && unknown.has(x.item),
  );
  return (
    <details>
      <summary>
        {t("Общая потребность в сырье", "Combined raw-material demand")}
      </summary>
      <p>
        {partial
          ? t(
              "Приблизительная верхняя граница: не все остатки известны.",
              "Upper bound only: some inventory is unknown.",
            )
          : t(
              "После распределения общего запаса и указанной очереди.",
              "After allocating shared stock and reported queue.",
            )}
      </p>
      {result.lines
        .filter((x) => x.external > 0n)
        .map((x) => (
          <p key={x.item}>
            {x.item} · {partial ? "≤ " : ""}
            {x.external.toLocaleString()}
          </p>
        ))}
      {!result.lines.some((x) => x.external > 0n) && (
        <p>
          {t(
            "Дополнительное сырьё не требуется.",
            "No additional raw materials needed.",
          )}
        </p>
      )}
    </details>
  );
}
export function BudgetEditor({
  stock,
  reserve,
  onChange,
}: {
  stock: Stock;
  reserve: Reserve;
  onChange: (stock: Stock, reserve: Reserve) => void;
}) {
  const [item, select] = useState("Honey");
  return (
    <section className="p2-budget">
      <h3>{t("Запасы и резерв", "Stock and reserves")}</h3>
      <label>
        {t("Ресурс", "Resource")}
        <select value={item} onChange={(e) => select(e.target.value)}>
          {resources.map((x) => (
            <option key={x}>{x}</option>
          ))}
        </select>
      </label>
      <label>
        {t("В наличии", "On hand")}
        <input
          aria-label={t("В наличии", "On hand")}
          inputMode="numeric"
          placeholder={t("Неизвестно", "Unknown")}
          value={stock[item] ?? ""}
          onChange={(e) => {
            const s = e.target.value;
            if (/^\d{0,30}$/.test(s))
              onChange(
                { ...stock, [item]: s ? BigInt(s).toString() : null },
                reserve,
              );
          }}
        />
      </label>
      <label>
        {t("Не расходовать", "Keep in reserve")}
        <input
          inputMode="numeric"
          value={reserve[item] ?? ""}
          placeholder="0"
          onChange={(e) => {
            const s = e.target.value;
            if (/^\d{0,30}$/.test(s))
              onChange(stock, {
                ...reserve,
                [item]: s ? BigInt(s).toString() : "0",
              });
          }}
        />
      </label>
      <p>
        {t("Можно распределить", "Available to allocate")}:{" "}
        {available(stock[item], reserve[item])?.toLocaleString() ?? "—"}
      </p>
    </section>
  );
}
export function EquipmentPanel({
  item,
  stock,
  reserve,
}: {
  item: string;
  stock: Stock;
  reserve: Reserve;
}) {
  const e = equipmentCatalog.find((v) => v.id === item);
  if (!e) return null;

  return (
    <section className="p2-equipment">
      <h3>{t("Цена предмета", "Purchase cost")}</h3>
      <dl>
        {Object.entries(e.cost).map(([m, n]) => {
          const a = available(stock[m], reserve[m]);
          return (
            <div key={m}>
              <dt>{m}</dt>
              <dd>
                {a === null ? "—" : a.toLocaleString()} /{" "}
                {BigInt(n).toLocaleString()}
              </dd>
            </div>
          );
        })}
      </dl>
      <EquipmentCraftBill items={[item]} stock={stock} reserve={reserve} />
    </section>
  );
}
