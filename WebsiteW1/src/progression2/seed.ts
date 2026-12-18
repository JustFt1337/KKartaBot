import { bees, sample } from "../../generated/rules.js";
import { encodeManualHive } from "../hiveCodec";
import type { HiveCell } from "../hiveDraft";
import { makeEquipmentGoal } from "./equipment";
import type { Account, Goal, Plan } from "./model";
import { makeMilestone, pauseUntil } from "./quests";
const label = (ru: string, en: string) =>
  typeof document !== "undefined" && document.documentElement.lang === "en"
    ? en
    : ru;
const hive = (level: number, later = false): string => {
  const index = (name: string) =>
    Math.max(
      0,
      bees.findIndex((x) => x === name || x === name + " Bee"),
    );
  const initial = sample();
  const cells: HiveCell[] = Array.from({ length: 50 }, (_, slot) => ({
    type: later && slot < 12 ? index("Buoyant") : (initial[slot]?.type ?? 0),
    level,
    gift: slot % 4 === 0,
    mutation: "",
    value: 0,
    equip: "",
  }));
  const encoded = encodeManualHive(cells);
  return encoded ? JSON.stringify(JSON.parse(encoded)) : "";
};
export function seedPlan(): Plan {
  const petal = makeMilestone("spirit-petal-1", "first-petal");
  const quest = pauseUntil(
    {
      ...makeMilestone("spirit-petal-2", "second-petal"),
      depends: { goal: "first-petal" },
    },
    "petal-belt",
  );
  const equipment: Goal[] = [
    {
      ...makeEquipmentGoal("Petal Belt", "petal-belt", 64),
      depends: { goal: "first-petal" },
      achieved: { fact: "gear:petal-belt", equals: true },
    },
    {
      ...makeEquipmentGoal("Petal Wand", "petal-wand", 63),
      depends: { goal: "first-petal" },
      achieved: { fact: "gear:petal-wand", equals: true },
    },
    {
      ...makeEquipmentGoal("Diamond Mask", "diamond-mask", 40),
      depends: { all: [{ goal: "petal-belt" }, { goal: "petal-wand" }] },
      achieved: { fact: "gear:diamond-mask", equals: true },
    },
    {
      ...makeEquipmentGoal("Cobalt Guard", "cobalt-guard", 10),
      optional: true,
      achieved: { fact: "gear:cobalt-guard", equals: true },
    },
  ];
  const current = hive(14);
  return {
    version: 2,
    goals: [
      ...equipment,
      {
        id: "hive-early",
        tree: "hive",
        title: label("Смешанный улей · 10", "Mixed hive · 10"),
        priority: 20,
        supersededBy: ["hive-developed"],
        details: { target: hive(10), current },
      },
      {
        id: "hive-developed",
        tree: "hive",
        title: label("Смешанный улей · 14", "Mixed hive · 14"),
        priority: 20,
        achieved: { fact: "hive:developed", equals: true },
        details: { target: hive(14), current },
      },
      {
        id: "hive-blue",
        tree: "hive",
        title: label("Синий улей · 15", "Blue hive · 15"),
        priority: 55,
        depends: { all: [{ goal: "hive-developed" }, { goal: "ssa" }] },
        details: { target: hive(15, true), current },
      },
      petal,
      quest,
      makeMilestone("black-diamond-egg", "diamond-egg"),
      makeMilestone("supreme-star", "ssa"),
      {
        id: "reserve-treats",
        tree: "resource",
        title: label("Запас лакомств", "Treat reserve"),
        priority: 15,
        achieved: { stock: "Treat", atLeast: "1000" },
        details: { resource: "Treat", atLeast: "1000" },
      },
      {
        id: "reserve-honey",
        tree: "resource",
        title: label("Запас мёда", "Honey reserve"),
        priority: 15,
        achieved: { stock: "Honey", atLeast: "1000000000" },
        details: { resource: "Honey", atLeast: "1000000000" },
      },
    ],
  };
}
export function seedAccount(): Account {
  return {
    facts: {
      "milestone:spirit-petal-1": true,
      "milestone:spirit-petal-2": false,
      "hive:developed": true,
      "milestone:supreme-star": false,
      "ssa-eligible": null,
      "gear:petal-belt": false,
      "gear:petal-wand": false,
    },
    stock: {
      Honey: "70000000000",
      "Spirit Petal": "1",
      "Star Jelly": "100",
      Glitter: "200",
      Glue: "300",
      Enzymes: "200",
      "Blue Extract": null,
      "Red Extract": null,
      Stinger: null,
      Treat: "2000",
      "Royal Jelly": null,
    },
    reserve: { Honey: "1000000000", Treat: "1000" },
    completed: [],
  };
}
