import { assessHive, snapshot } from "./hive";
import { solve } from "./solver";
import type { Condition, Goal } from "./model";
import type { StudioState } from "./persistence";

export function evaluateStudio(s: StudioState) {
  const account = { ...s.account, facts: { ...s.account.facts } };
  const goals = s.plan.goals.map((g): Goal => {
    if (g.tree !== "hive" || !g.details) return g;
    const assessment = assessHive(g.details, snapshot(g.details.current));
    const key = "hive-snapshot:" + g.id;
    account.facts[key] =
      assessment.state === "unknown" ? null : assessment.state === "met";
    const checked: Condition = { fact: key, equals: true };
    // A user-defined dependency still applies: a similar composition does not prove ownership of an SSA.
    const requirements = [checked, ...(g.depends ? [g.depends] : [])];
    return {
      ...g,
      achieved: g.achieved
        ? { any: [g.achieved, { all: requirements }] }
        : { all: requirements },
    };
  });
  const result = solve({ ...s.plan, goals }, account);
  // A verified, explicitly declared later stage outranks an inferred match on an early target.
  for (const g of goals)
    if (
      g.tree === "hive" &&
      !account.completed.includes(g.id) &&
      result[g.id]?.status === "done" &&
      g.supersededBy?.some(
        (id) =>
          result[id]?.status === "done" || result[id]?.status === "skipped",
      )
    )
      result[g.id] = {
        status: "skipped",
        reason: "A later stage is confirmed",
      };
  return result;
}
