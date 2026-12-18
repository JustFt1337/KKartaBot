import { useId, useState } from "react";
import { BudgetEditor, EquipmentCraftBill } from "./EquipmentPanel";
import { evaluateStudio } from "./observed";
import type { StudioState } from "./persistence";
import { t } from "../ui";
import "./resourceBoard.css";
const norm = (value: string) => (!value ? "0" : BigInt(value).toString());

export function ResourceBoard({
  state,
  onChange,
}: {
  state: StudioState;
  onChange: (next: StudioState) => void;
}) {
  const ids = useId();
  const result = evaluateStudio(state);
  const spenders = state.plan.goals.filter(
    (g) =>
      Object.keys(g.cost ?? {}).length > 0 &&
      !["done", "skipped", "cycle"].includes(result[g.id]?.status),
  );
  const [pickedGoal, pickGoal] = useState(""),
    [picked, pick] = useState("");
  const goal = spenders.find((g) => g.id === pickedGoal) ?? spenders[0];
  const materials = Object.keys(goal?.cost ?? {});
  const material = materials.includes(picked) ? picked : materials[0];
  const setHold = (value: string) => {
    if (!/^\d{0,30}$/.test(value) || !goal || !material) return;
    const hold = { ...(state.plan.allocations?.[goal.id] ?? {}) };
    const number = norm(value);
    if (number === "0") delete hold[material];
    else hold[material] = number;
    const allocations = { ...state.plan.allocations };
    if (Object.keys(hold).length) allocations[goal.id] = hold;
    else delete allocations[goal.id];
    onChange({ ...state, plan: { ...state.plan, allocations } });
  };
  const costs = spenders
    .filter((g) => g.tree === "equipment" && g.catalogId)
    .map((g) => g.catalogId!);
  return (
    <div className="p2-resource-board">
      <BudgetEditor
        stock={state.account.stock}
        reserve={state.account.reserve}
        onChange={(stock, reserve) =>
          onChange({ ...state, account: { ...state.account, stock, reserve } })
        }
      />
      <section>
        <h3>{t("Резерв под цель", "Reserve for a goal")}</h3>
        {goal ? (
          <>
            <label htmlFor={ids + "-goal"}>{t("Цель", "Goal")}</label>
            <select
              id={ids + "-goal"}
              value={goal.id}
              onChange={(e) => {
                pickGoal(e.target.value);
                pick("");
              }}
            >
              {spenders.map((v) => (
                <option key={v.id} value={v.id}>
                  {v.title}
                </option>
              ))}
            </select>
            <div className="p2-reserve-fields">
              <label>
                {t("Материал", "Material")}
                <select value={material} onChange={(e) => pick(e.target.value)}>
                  {materials.map((v) => (
                    <option key={v}>{v}</option>
                  ))}
                </select>
              </label>
              <label>
                {t("Зарезервировано", "Reserved")}
                <input
                  inputMode="numeric"
                  value={state.plan.allocations?.[goal.id]?.[material] ?? ""}
                  onChange={(e) => setHold(e.target.value)}
                  placeholder="0"
                />
              </label>
            </div>
            <p>
              {t(
                "Другие цели не смогут потратить этот резерв. Остатки в игре не меняются.",
                "Other goals cannot use this reserve. Your in-game stock does not change.",
              )}
            </p>
          </>
        ) : (
          <p>
            {t(
              "Нет незавершённых целей с известной стоимостью.",
              "No unfinished goals with a known cost.",
            )}
          </p>
        )}
      </section>
      {!!costs.length && (
        <section className="p2-combined">
          <EquipmentCraftBill
            items={costs}
            stock={state.account.stock}
            reserve={state.account.reserve}
          />
        </section>
      )}
    </div>
  );
}
