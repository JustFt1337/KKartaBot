import type { Goal, Condition } from "./model";
const wiki = "https://beeswarmsimulatorwiki.com/wiki/";
export const milestoneCatalog = [
  {
    id: "black-diamond-egg",
    tree: "quest",
    npc: "Black Bear",
    title: "Quest Of Legends",
    reward: "Diamond Egg",
    source: wiki + "black-bear/",
    requirements: [
      "White Pollen × 500,000",
      "Red Pollen × 500,000",
      "Blue Pollen × 500,000",
    ],
  },
  {
    id: "spirit-petal-1",
    tree: "quest",
    npc: "Spirit Bear",
    title: "Sway Away · 10",
    reward: "Spirit Petal I",
    source: wiki + "spirit-bear/",
    requirements: [
      "35 bees → Spirit Bear",
      "10 Master Badges",
      "150,000,000 White Pollen",
    ],
  },
  {
    id: "spirit-petal-2",
    tree: "quest",
    npc: "Spirit Bear",
    title: "Tickle The Wind · 20",
    reward: "Spirit Petal II",
    source: wiki + "spirit-bear/",
    requirements: ["35 bees → Spirit Bear", "Spirit Bear · 1–19"],
  },
  {
    id: "supreme-star",
    tree: "amulet",
    npc: "Star Hall",
    title: "Supreme Star Amulet",
    reward: "Supreme Star Amulet",
    source: wiki + "star-hall/",
    requirements: ["40 distinct Gifted Bee types discovered"],
  },
] as const;
export type QuestMode = "background" | "priority" | "focused" | "manual";
export const questPriorities = {
  background: 10,
  priority: 50,
  focused: 90,
  manual: 0,
};
export function makeMilestone(catalogId: string, id: string): Goal {
  const m = milestoneCatalog.find((x) => x.id === catalogId);
  if (!m) throw Error("Unknown milestone");
  return {
    id,
    tree: m.tree,
    title: m.title,
    catalogId,
    priority: 50,
    achieved: { fact: "milestone:" + catalogId, equals: true },
    details: { mode: "priority" },
    ...(m.tree === "amulet"
      ? { depends: { fact: "ssa-eligible", equals: true } as Condition }
      : {}),
  };
}
export function changeMode(g: Goal, mode: QuestMode): Goal {
  return {
    ...g,
    priority: questPriorities[mode],
    details: { ...g.details, mode },
  };
}
export function pauseUntil(g: Goal, target: string): Goal {
  const old = g.details?.pauseId;
  // Recover the existing non-pause clause from the validated condition tree.
  // Never bring a hidden copy in imported metadata back into the solver.
  let base = g.depends;
  if (typeof old === "string" && base) {
    const isOld = (c: Condition) => "goal" in c && c.goal === old;
    if (isOld(base)) base = undefined;
    else if ("all" in base) {
      const remaining = base.all.filter((c) => !isOld(c));
      base =
        remaining.length === 0
          ? undefined
          : remaining.length === 1
            ? remaining[0]
            : { all: remaining };
    }
  }
  const depends = target
    ? base
      ? { all: [base, { goal: target }] }
      : { goal: target }
    : base;
  const details = { ...g.details };
  delete details.pauseId;
  delete details.pauseBase;
  if (target) {
    details.pauseId = target;
  }
  return { ...g, depends, details };
}
/** Ordered within the named reward chain (not a global quest ID). */
export function questSteps(id: string): string[] {
  const spirit = [
    "Spirit's Starter",
    "The First Offering",
    "Rules of The Road",
    "QR Quest",
    "Pleasant Pastimes",
    "Nature's Lessons",
    "The Gifts Of Life",
    "Out-Questing Questions",
    "Forcefully Friendly",
    "Sway Away",
    "Memories of Memories",
    "Beans Becoming",
    "Do You Bee-lieve in Magic?",
    "The Ways Of The Winds",
    "Beauty Duty",
    "Witness Grandeur",
    "Beeternity",
    "A Breath Of Blue",
    "Glory Of Goo",
    "Tickle The Wind",
  ];
  if (id === "spirit-petal-1") return spirit.slice(0, 10);
  if (id === "spirit-petal-2") return spirit;
  if (id === "black-diamond-egg")
    return [
      "Colorless Collection",
      "Spirit Of Springtime",
      "Weed Wacker 2",
      "Pollen Fetcher 3",
      "Lucky Landscaping",
      "Azure Adventure",
      "Pink Pineapples",
      "Blue Mushrooms",
      "Cobweb Sweeper 2",
      "Rojo-A-Go-Go",
      "Pumpkin Plower",
      "Pollen Fetcher 4",
      "Bouncing Around Biomes",
      "Blue Pineapples",
      "Rose Request",
      "Search For The White Clover",
      "Stomping Grounds",
      "Collecting Cliffside",
      "Mountain Meandering",
      "Quest Of Legends",
    ];
  return [];
}
