import approved from "../generated/images.json";
const images: Record<string, string> = approved;
export function imageFor(id: string) {
  return images["model:" + id] || images[id];
}
