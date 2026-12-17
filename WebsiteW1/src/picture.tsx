import { CSSProperties } from "react";
import { entries, imageFor } from "./assets";
export function Picture({ id, size = 34 }: { id: string; size?: number }) {
  const src = imageFor(id),
    name = entries.get(id)?.name || id;
  return src ? (
    <img
      src={src}
      className="game-raster"
      height={size}
      width={size}
      alt={name}
      decoding="async"
    />
  ) : (
    <span
      className="asset-missing"
      style={{ "--asset-size": size + "px" } as CSSProperties}
      title={name}
    >
      {name
        .split(" ")
        .slice(0, 2)
        .map((s) => s[0])
        .join("")}
    </span>
  );
}
