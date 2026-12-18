export type Tree =
  | "equipment"
  | "hive"
  | "quest"
  | "amulet"
  | "resource"
  | "custom";
export type Scalar = string | boolean | number;
export type Condition =
  | { all: Condition[] }
  | { any: Condition[] }
  | { goal: string }
  | { fact: string; equals: Scalar }
  | { stock: string; atLeast: string };
export type Goal = {
  id: string;
  tree: Tree;
  title: string;
  priority: number;
  optional?: boolean;
  depends?: Condition;
  achieved?: Condition;
  supersededBy?: string[];
  cost?: Record<string, string>;
  catalogId?: string;
  details?: Record<string, unknown>;
};
export type Account = {
  facts: Record<string, Scalar | null>;
  stock: Record<string, string | null>;
  reserve: Record<string, string>;
  completed: string[];
};
export type Plan = {
  version: 2;
  goals: Goal[];
  allocations?: Record<string, Record<string, string>>;
};
export type Status =
  | "done"
  | "skipped"
  | "ready"
  | "blocked"
  | "unknown"
  | "conflict"
  | "cycle";
export type Result = { status: Status; reason: string };
