import { t } from "../ui";
import type { Goal } from "./model";
import {
  milestoneCatalog,
  changeMode,
  questSteps,
  pauseUntil,
  questPriorities,
  type QuestMode,
} from "./quests";
export function QuestAmuletPanel({
  goal,
  goals,
  onChange,
}: {
  goal: Goal;
  goals: Goal[];
  onChange: (g: Goal) => void;
}) {
  const m = milestoneCatalog.find((v) => v.id === goal.catalogId);
  if (!m) return null;
  return (
    <section className="p2-quest-editor">
      <h3>{m.npc}</h3>
      <p>
        {m.title} → <strong>{m.reward}</strong>
      </p>
      <details>
        <summary>{t("Условия и источник", "Requirements and source")}</summary>
        <ul>
          {m.requirements.map((v) => (
            <li key={v}>{v}</li>
          ))}
        </ul>
        <a href={m.source} target="_blank" rel="noreferrer">
          {t("Полные условия и награды", "Full requirements and rewards")} ↗
        </a>
      </details>
      {m.tree === "quest" && (
        <details>
          <summary>
            {t("Квесты до награды", "Quests to this reward")} ·{" "}
            {questSteps(m.id).length}
          </summary>
          <ol style={{ maxHeight: 190, overflowY: "auto", paddingLeft: 30 }}>
            {questSteps(m.id).map((s) => (
              <li key={s}>{s}</li>
            ))}
          </ol>
        </details>
      )}
      {m.tree === "quest" && (
        <label>
          {t("Режим цепочки", "Chain mode")}
          <select
            value={String(goal.details?.mode ?? "priority")}
            onChange={(e) =>
              onChange(changeMode(goal, e.target.value as QuestMode))
            }
          >
            {Object.keys(questPriorities).map((v, i) => (
              <option value={v} key={v}>
                {t(["Фоновый", "Приоритетный", "Фокус", "Ручной"][i], v)}
              </option>
            ))}
          </select>
        </label>
      )}
      <label>
        {t("Пауза до цели", "Pause until goal")}
        <select
          value={String(goal.details?.pauseId ?? "")}
          onChange={(e) => onChange(pauseUntil(goal, e.target.value))}
        >
          <option value="">
            {t("Без дополнительной паузы", "No additional pause")}
          </option>
          {goals
            .filter((v) => v.id !== goal.id)
            .map((v) => (
              <option key={v.id} value={v.id}>
                {v.title}
              </option>
            ))}
        </select>
      </label>
    </section>
  );
}

export function QuestQueue({
  goals,
  statuses,
  onPick,
}: {
  goals: Goal[];
  statuses: Record<string, { status: string }>;
  onPick: (g: Goal) => void;
}) {
  const ranked = goals
    .filter(
      (g) =>
        g.tree === "quest" &&
        g.details?.mode !== "manual" &&
        statuses[g.id]?.status === "ready",
    )
    .sort(
      (a, b) =>
        b.priority - a.priority || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0),
    );
  const lead = ranked[0];
  const manual = goals.filter(
    (g) =>
      g.tree === "quest" &&
      g.details?.mode === "manual" &&
      statuses[g.id]?.status !== "done",
  ).length;
  return (
    <section className="p2-quest-queue">
      <h3>{t("Какой квест взять следующим", "What to work on next")}</h3>
      {lead ? (
        <>
          <button onClick={() => onPick(lead)}>{lead.title} ↗</button>
          <p>
            {ranked[1]?.priority === lead.priority
              ? t(
                  "Приоритеты совпали; для повторяемости использован стабильный порядок. Можно изменить приоритет в свойствах.",
                  "Priorities tie; a stable order breaks the tie. You can change priorities in the inspector.",
                )
              : t(
                  "Это доступная цепочка с наивысшим приоритетом. Другие цепочки можно продолжать параллельно.",
                  "This available chain has the highest priority. Other chains can still run in parallel.",
                )}
          </p>
        </>
      ) : (
        <p>
          {t(
            "Нет доступных цепочек с автоматическим выбором приоритета.",
            "No available chain with automatic priority ordering.",
          )}
        </p>
      )}
      {!!manual && (
        <p>
          {t("В ручном режиме: ", "Manual chains: ")}
          {manual}
        </p>
      )}
    </section>
  );
}
