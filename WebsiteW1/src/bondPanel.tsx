import "./bondPanel.css";
import { useState } from "react";
import { bond } from "../generated/rules";
import { Picture } from "./picture";
import { Icon, t } from "./ui";
import { planBond, supportedBondLevels, type BondGroup, type BondProblem } from "./bondPlan";

const fresh = (): BondGroup => ({from: 1, to: 2, bees: 1, progress: 0});
export function useBondPlanner() {
  const [groups, setGroups] = useState<BondGroup[]>([fresh()]);
  const [bonus, setBonus] = useState("0");
  const [owned, setOwned] = useState(0);
  return {groups, setGroups, bonus, setBonus, owned, setOwned};
}
function IntegerField({label, value, min, max, change}: {
  label: string; value: number; min: number; max: number; change: (n: number) => void;
}) {
  return <label>{label}<input type="number" step={1} min={min} max={max}
    value={Number.isFinite(value) ? value : ""} onChange={(e) => change(e.currentTarget.valueAsNumber)} /></label>;
}
function explain(problem: BondProblem) {
  switch (problem) {
    case "table": return t("Таблица уровней недоступна.", "Level data unavailable.");
    case "groups": return t("Добавьте от 1 до 50 групп.", "Add between 1 and 50 groups.");
    case "count": return t("Число пчёл должно быть целым; вместе не более 50.", "Use positive whole bee counts, up to 50 in total.");
    case "level": return t("Выберите уровни 1–22; цель не может быть ниже начального уровня.", "Use levels 1–22; the target cannot be below the current level.");
    case "progress": return t("Укажите целый накопленный Bond: от нуля до следующего уровня, не включая его. Для уровня 22 укажите 0.", "Enter whole bond earned within the current level, below the next threshold. At level 22, enter 0.");
    case "bonus": return t("Введите бонус от 0 до 1000%, до двух знаков после запятой.", "Enter a bonus from 0 to 1000%, up to two decimal places.");
    case "inventory": return t("Укажите запас лакомств целым неотрицательным числом.", "Enter a nonnegative whole treat inventory.");
  }
}
export function BondPanel({planner, builderLevels, fmt}: {
  planner: ReturnType<typeof useBondPlanner>; builderLevels: number[]; fmt: (n: number | bigint) => string;
}) {
  const { groups, setGroups, bonus, setBonus, owned, setOwned } = planner;
  const maxLevel = Math.min(supportedBondLevels, bond.length);
  const plan = planBond(bond, groups, bonus, owned);
  const edit = (index: number, patch: Partial<BondGroup>) =>
    setGroups(rows => rows.map((g, i) => i === index ? {...g, ...patch} : g));
  return <>
    <div className="line spread heading"><h1>{t("Прокачка улья", "Bond calculator")}</h1>
      <button onClick={() => {
        const counts = new Map<number, number>();
        for (const l of builderLevels) counts.set(l, (counts.get(l) || 0) + 1);
        setGroups([...counts].map(([from, bees]) => ({from, to: Math.min(maxLevel, from + 1), bees, progress: 0})));
      }}>{t("Из Hive Builder", "Use builder")}</button>
    </div>
    <div className="split">
      <section><h2>{t("Группы пчёл", "Bee groups")}</h2>
        <p>{t("Объединяйте пчёл с одинаковым уровнем и прогрессом. Если прогресс неизвестен, оставьте 0: это верхняя оценка.", "Group bees with the same level and progress. If progress is unknown, leave 0 for an upper estimate.")}</p>
        {groups.map((g, i) => <fieldset className="bond-group" key={i}>
          <legend>{t("Группа", "Group")} {i + 1}</legend>
          <div className="bond-fields">
            <IntegerField label={t("С уровня", "From level")} value={g.from} min={1} max={maxLevel}
              change={from => edit(i, {from, progress: 0})} />
            <IntegerField label={t("До уровня", "To level")} value={g.to} min={1} max={maxLevel} change={to => edit(i, {to})} />
            <IntegerField label={t("Пчёлы", "Bees")} value={g.bees} min={1} max={50} change={bees => edit(i, {bees})} />
            <IntegerField label={t("Bond на текущем уровне, на пчелу", "Current-level bond per bee")} value={g.progress} min={0}
              max={Number.isInteger(g.from) && g.from > 0 && g.from < maxLevel ? bond[g.from] - bond[g.from - 1] - 1 : 0}
              change={progress => edit(i, {progress})} />
            <button type="button" className="bare" aria-label={t("Удалить группу", "Remove group") + " " + (i + 1)}
              onClick={() => setGroups(rows => rows.filter((_, n) => n !== i))}><Icon id="close" /></button>
          </div>
        </fieldset>)}
        <button disabled={groups.length >= 50} onClick={() => setGroups(rows => [...rows, fresh()])}>
          <Icon id="plus" />{t("Группа", "Group")}
        </button>
        <label>{t("Бонус Bond от лакомств, %", "Bond from treats bonus, %")}
          <input type="text" inputMode="decimal" maxLength={8} value={bonus} onChange={e => setBonus(e.currentTarget.value)} />
        </label>
        <IntegerField label={t("Лакомства в запасе", "Treat inventory")} value={owned} min={0} max={Number.MAX_SAFE_INTEGER} change={setOwned} />
      </section>
      <section aria-live="polite">
        <div className="line"><Picture id="item:Treat" size={48} /><h2>{t("Лакомства", "Treats")}</h2></div>
        {!plan.ok ? <p>{plan.row !== undefined && t("Группа ", "Group ") + (plan.row + 1) + ": "}{explain(plan.reason)}</p> : <>
          <p>{t("Осталось набрать Bond", "Bond still needed")}</p><strong>{fmt(plan.bond)}</strong>
          <p>{t("Всего нужно лакомств", "Total treats needed")}</p><strong>{fmt(plan.treats)}</strong>
          <p>{t("Осталось купить", "To buy")}</p><strong>{fmt(plan.buy)}</strong>
          {plan.rows.length > 1 && <details><summary>{t("По группам", "Per group")}</summary><ol>
            {plan.rows.map((r, i) => <li key={i}>{t("Лакомства", "Treats")}: {fmt(r.treats)}</li>)}
          </ol></details>}
        </>}
        <p>{t("Ручная оценка для обычных Treats: 10 Bond плюс введённый бонус. Прогресс из игры не считывается. Округление вверх выполняется для каждой пчелы отдельно.", "Manual estimate for basic Treats: 10 bond plus your bonus. No in-game progress is read. Whole treats are rounded up per bee.")}</p>
        <a className="primary" href="/#recipe">{t("К рецептам →", "Recipes →")}</a>
      </section>
    </div>
  </>;
}
