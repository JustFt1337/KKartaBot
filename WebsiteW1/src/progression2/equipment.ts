import { gear } from "../blenderCatalog";
export const equipmentCatalog = Object.entries(gear).map(
  ([id, [category, ingredients]]) => ({
    id,
    category,
    cost: Object.fromEntries(
      Object.entries(ingredients).map(([k, n]) => [k, String(n)]),
    ) as Record<string, string>,
  }),
);
export function makeEquipmentGoal(id: string, goalId: string, priority = 1) {
  const entry = equipmentCatalog.find((v) => v.id === id);
  if (!entry) throw new Error("Unknown equipment");
  return {
    id: goalId,
    tree: "equipment" as const,
    title: id,
    priority,
    catalogId: id,
    cost: { ...entry.cost },
  };
}
export function available(stock: string | null | undefined, reserve = "0") {
  if (
    typeof stock !== "string" ||
    !/^\d{1,60}$/.test(stock) ||
    !/^\d{1,60}$/.test(reserve)
  )
    return null;
  const n = BigInt(stock) - BigInt(reserve);
  return n < 0n ? 0n : n;
}
