// Adapt only the shared Phase A workflows and W0 rules. Fail closed on upstream drift.
import {
  readFileSync as read,
  writeFileSync as write,
  mkdirSync,
  copyFileSync,
} from "node:fs";
const w0 = (name) => read("../WebsiteW0/" + name, "utf8");
if (process.argv[2] === "demo") {
  mkdirSync("demo", { recursive: true });
  const html = w0("index.html");
  for (const [, name] of html.matchAll(/(?:src|href)="([\w.-]+)"/g))
    copyFileSync("../WebsiteW0/" + name, "demo/" + name);
  write(
    "demo/index.html",
    html.replace(
      "<body>",
      "<body><strong>DEMO · Offline · Только тестовые данные</strong>",
    ),
  );
  process.exit();
}
mkdirSync("generated", { recursive: true });
function part(source, start, end) {
  const i = source.indexOf(start),
    j = source.indexOf(end, i + 1);
  if (i < 0 || j <= i) throw Error("Missing boundary " + start + " / " + end);
  return source.slice(i, j);
}
const old = read("../kk/web/app.js", "utf8");
const chunk = (a, b) => part(old, a, b);
write(
  "generated/phase.js",
  [
    "export function workflows({api,route,user,en,refresh,pendingCode,pairTicket,token}){let busy=false,timer;",
    chunk("const t =", "const main ="),
    chunk("function el(", "async function api(").replace(
      'toLocaleString(en ? "en-GB" : "ru-RU")',
      'toLocaleString(en ? "en-GB" : "ru-RU",{timeZone:user?.tz||"UTC"})',
    ),
    chunk("function errorText(", "function auth()"),
    chunk("const sections =", "function cabinet()"),
    'function panel(){const page=route,u=user,l=u.license,pane=block(),active=u.profiles.filter(x=>x.active),slots=active.length+" / "+l.slots;',
    chunk("  const info = (key", '  if (page === "account")'),

    chunk('if (page === "license")', '  } else if (page === "settings")'),

    "} return pane}",
    chunk("const licensePresets =", "function render()"),
    "return {panel,telegram,errorText,administration(){const pane=block();admin(pane);return pane}}}",
  ].join("\n"),
);
const data = w0("data.js"),
  registry = JSON.parse(w0("asset-registry.json"));
const faces = registry.entries.filter((e) => e.category === "Bee Faces");
if (faces.length !== 46) throw Error("Bee catalog changed");
write(
  "generated/rules.js",
  [
    "const kartaAssetRegistry={entries:" +
      JSON.stringify(
        faces.map(({ name, key, category, meta }) => ({
          name,
          key,
          category,
          meta,
        })),
      ) +
      "};const assetByKey=new Map(kartaAssetRegistry.entries.map(e=>[e.key,e]));",
    part(data, "const players", "const stockNames"),
    part(data, "const stockNames", "let zone"),
    part(data, "const titles", "const privacy"),
    w0("mutations.js"),
    w0("gear.js"),
    part(w0("hive.js"), "const rarityFill", "function hiveRenderer"),
    "export {titles,players,sample,demoStock,bees,stockNames,bond,recipe,paths,mutations,compatibleGear,coordinates,rarityFill,assetByKey}",
  ].join("\n"),
);
const assets = JSON.parse(
  w0("assets.js").split("=", 2)[0] === "const assets"
    ? w0("assets.js").slice("const assets=".length).trim().replace(/;$/, "")
    : "{}",
);
write(
  "generated/media.json",
  JSON.stringify({
    client: assets.client,
    regular: assets["400Regular"],
    bold: assets["700Bold"],
  }),
);
// Only the registry's reviewed release pack can supply game artwork.
const { createHash } = await import("node:crypto");
const pack = JSON.parse(
  part(w0("asset-pack.js"), "Object.freeze(", ");").slice(
    "Object.freeze(".length,
  ),
);
const images = await (await import("./web-art.mjs")).webArt(registry);
for (const [key, a] of Object.entries(pack)) {
  if (Object.hasOwn(images, key)) throw Error("Duplicate web asset: " + key);
  const entry = registry.entries.find((e) => e.key === key);
  if (
    !entry ||
    entry.visualStatus === "conflict" ||
    entry.rights === "blocked" ||
    !a.reviewer?.trim() || !a.evidence?.trim() ||
    a.rights !== "approved" ||
    a.visualStatus !== "verified" ||
    entry.sha256 !== a.sourceSha256 ||
    !/^game-assets\/[a-z0-9-]+-[a-f0-9]{12}\.webp$/.test(a.path)
  )
    throw Error("Unapproved asset");
  const data = read("../WebsiteW0/" + a.path);
  if (createHash("sha256").update(data).digest("hex") !== a.sha256)
    throw Error("Asset checksum mismatch");
  images[key] = "data:image/webp;base64," + data.toString("base64");
}
write("generated/images.json", JSON.stringify(images));

const catalog = registry.entries.map(
  ({ key, name, tint, aliases, visualStatus }) => ({
    key,
    name,
    tint,
    aliases,
    visualStatus,
  }),
);
write("generated/catalog.json", JSON.stringify(catalog));
// Keep the approved review selectors out of Studio, auth and public pages.
write("generated/overview.css", ".w24 {\n" + read("review/overview.css","utf8") + "\n}\n");
