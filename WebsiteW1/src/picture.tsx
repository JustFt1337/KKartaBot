import { CSSProperties, useState } from "react";
import { canonical, entries, imageFor } from "./assets";
export function Picture({ id, size = 34 }: { id: string; size?: number }) {
  const [failed, fail] = useState("");
  const src = imageFor(id),
    name = entries.get(canonical(id))?.name || id;
  return src && src !== failed ? (
    <img
      src={src}
      className="game-raster"
      height={size}
      width={size}
      alt={name}
      decoding="async"
      loading="lazy"
      onError={() => fail(src)}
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
