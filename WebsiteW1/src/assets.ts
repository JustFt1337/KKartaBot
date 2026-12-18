import { resolver } from "./registry";
import approved from "../generated/images.json";
import catalog from "../generated/catalog.json";
import { stockNames } from "../generated/rules";
const images: Record<string, string> = approved;
export const entries = new Map(catalog.map((e) => [e.key, e]));
export const canonical = resolver(catalog);
export function imageFor(key: string) {
  const id = canonical(key);
  if (entries.get(id)?.visualStatus === "conflict") return;
  return (id.startsWith("npc:") ? images["model:" + id] : undefined) ?? images[id];
}
export const itemKey = (i: number) =>
  i < 3 ? "planter:" + stockNames[i] + " Planter" : "item:" + stockNames[i];
export const cubKeys = [
  "Robo",
  "Stick",
  "Brown",
  "Doodle",
  "Gingerbread",
  "Noob",
  "Gloomy",
  "Peppermint",
  "Snow",
  "Bee",
  "Star",
  "Petal",
].map((x) => "cub:" + x + " Cub");
