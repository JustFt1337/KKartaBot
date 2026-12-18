// Private visual QA only. Neither Docker nor npm run build imports this entry.
import "./prepare.mjs";
import { readFileSync, realpathSync } from "node:fs";
import { resolve } from "node:path";
import { createHash } from "node:crypto";
import { build } from "vite";
const root = realpathSync(process.argv[2]);
const inside = (path, dir) => path === dir || path.startsWith(dir + "/");
if (inside(root, realpathSync("..")))
  throw Error("Keep review cache outside checkout");
const raw = readFileSync(resolve(root, "review.js"), "utf8").trim();
if (!raw.startsWith("const privateReview=") || !raw.endsWith(";"))
  throw Error("Expected W0 review_cache.py manifest");
const manifest = JSON.parse(raw.slice("const privateReview=".length, -1));
const registry = JSON.parse(
  readFileSync("../WebsiteW0/asset-registry.json", "utf8"),
);
const inspected = JSON.parse(readFileSync("visual-review.json", "utf8"));
const images = JSON.parse(readFileSync("generated/images.json", "utf8"));
for (const [key, a] of Object.entries(manifest)) {
  if (key === "npc:Stick Bug") continue; // historical overlay contains an amulet
  const e = registry.entries.find((x) => x.key === key);
  if (
    !e ||
    !e.sha256 ||
    e.sha256 !== a.sourceSha256 ||
    a.rights !== "review-only" ||
    !/^review\/[a-f0-9]{64}\.webp$/.test(a.path) ||
    a.path !== "review/" + a.sha256 + ".webp"
  )
    throw Error(key);
  if (e.visualStatus === "conflict") continue;
  const path = realpathSync(resolve(root, a.path));
  if (!inside(path, root)) throw Error(key);
  const bytes = readFileSync(path);
  if (createHash("sha256").update(bytes).digest("hex") !== a.sha256)
    throw Error(key);
  if (key.startsWith("beequip:") && inspected[key]?.reviewWebp !== a.sha256) continue;
  images[key] ??= "data:image/webp;base64," + bytes.toString("base64");
}
if (!Object.keys(manifest).length) throw Error("Empty review");
// Pinned disposable W0.2 portraits, faces, equipment and W0.3 HD replacements.
const pins = JSON.parse(readFileSync("review-pins.json", "utf8"));
const stick = registry.entries.find(e => e.key === "npc:Stick Bug");
pins[stick.key] = ["private/stick-bug.webp", stick.sha256];
for (const [key, [file, digest]] of Object.entries(pins)) {
  if (!/^private\/[a-zA-Z0-9-]+\.(webp|png)$/.test(file)) throw Error(file);
  const path = realpathSync(resolve(root, file));
  if (!inside(path, root)) throw Error(file);
  const bytes = readFileSync(path);
  if (createHash("sha256").update(bytes).digest("hex") !== digest)
    throw Error(key);
  // The original tiny sprites can carry adjacent atlas pixels. Keep their
  // integrity check but prefer the separately pinned, inspected W0 render.
  if (key.startsWith("beequip:") && images[key]) continue;
  images[key] =
    "data:image/" +
    file.split(".").pop() +
    ";base64," +
    bytes.toString("base64");
}
const overview = process.argv[3] === "--overview";
const live = process.argv[3] === "--live";
// Do not ship unrelated records (stickers, masks, tools) to the phone.
for (const key of Object.keys(images))
  if (
    !((overview || live) && /^field:(Bamboo Field|Mushroom Field|Pineapple Patch|Spider Field)$/.test(key)) &&
    !/^(bee:|bee3d:|beequip:|npc:Stick Bug$|model:npc:|cub:|item:|nectar:|amulet:|planter:|field:Clover Field)/.test(
      key,
    )
  )
    delete images[key];
await build({
  plugins: [
    {
      name: "private-review",
      enforce: "pre",
      load(id) {
        if (id === resolve("generated/images.json"))
          return JSON.stringify(images);
      },
    },
  ],
  build: overview ? {
    outDir: resolve(root, "native"),
    emptyOutDir: false,
    rollupOptions: { input: resolve("review/index.html") },
  } : { outDir: resolve(root, live ? "live" : "w1"), emptyOutDir: false },
});
