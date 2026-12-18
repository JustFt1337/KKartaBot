// Build only. No browser fetches, private overlays or runtime host configuration.
import { readFile, mkdir, writeFile } from "node:fs/promises";
import { createHash } from "node:crypto";
import { setTimeout as sleep } from "node:timers/promises";
import { parse } from "csv-parse/sync";
import sharp from "sharp";

const scopePin = "ab0c2435ba120e4ef216ef61f46b0e8c87b3dd5525e2ca54ea9940e7b26bb4d9";
const digest = data => createHash("sha256").update(data).digest("hex");
const hosts = new Set(["tr.rbxcdn.com", "wikiassets.net", "bssmvalues.com", "raw.githubusercontent.com"]);
const cache = "generated/art-cache/";
const max = 16 * 1024 * 1024;

async function source(entry) {
  const local = cache + entry.sha256;
  try {
    const data = await readFile(local);
    if (digest(data) === entry.sha256) return data;
  } catch (e) {
    if (e.code !== "ENOENT") throw e;
  }
  const url = new URL(entry.reviewSource);
  if (url.protocol !== "https:" || !hosts.has(url.host) || url.username || url.password)
    throw Error("Unexpected art origin for " + entry.key);
  for (let attempt = 0; attempt < 3; attempt++) {
    if (attempt) await sleep(1000 * 2 ** attempt);
    const res = await fetch(url, {redirect:"error", signal:AbortSignal.timeout(25000)})
      .catch(() => null);
    if (!res || res.status === 429 || res.status >= 500) {
      await res?.body?.cancel();
      continue;
    }
    if (!res.ok) throw Error(entry.key + " HTTP " + res.status);
    const chunks = [];
    let size = 0;
    for await (const chunk of res.body) {
      size += chunk.length;
      if (size > max) throw Error("Oversized source: " + entry.key);
      chunks.push(chunk);
    }
    const data = Buffer.concat(chunks);
    if (digest(data) !== entry.sha256) throw Error("Source checksum mismatch: " + entry.key);
    await writeFile(local, data);
    return data;
  }
  throw Error("Source unavailable: " + entry.key);
}

export async function webArt(registry, rebuild = false) {
  const csv = await readFile("../docs/W212/source-scope.csv");
  if (digest(csv) !== scopePin) throw Error("Web scope changed; review key and source pins");
  const rows = parse(csv, {bom:true, columns:true});
  const outputs = JSON.parse(await readFile("web-art-pins.json", "utf8"));
  const entries = new Map(registry.entries.map(e => [e.key, e]));
  const keys = new Set();
  const inputs = new Map();
  for (const row of rows) {
    const e = entries.get(row.key);
    if (keys.has(row.key) || !e || row.publication !== "approved-web" ||
        row.source_sha256 !== e.sha256 || row.source_reference !== e.source ||
        e.rights === "blocked" || !["verified","screened"].includes(e.visualStatus))
      throw Error("Unapproved mapping: " + row.key);
    keys.add(row.key);
    inputs.set(e.sha256, e);
  }
  const avatars = JSON.parse(await readFile("../kk/avatars.json", "utf8"));
  if (keys.size !== 372 || inputs.size !== 371 || Object.keys(avatars).some(k => !keys.has(k)))
    throw Error("Incomplete website catalog");
  // Ship the approved static WebP module with the source tree. Release
  // builds must not depend on transient thumbnail responses or CDN changes.
  if (!rebuild) {
    const packed = JSON.parse(await readFile("web-art-pack.json", "utf8"));
    if (Object.keys(packed).length !== keys.size) throw Error("Incomplete web pack");
    for (const {key, source_sha256} of rows) {
      const pin = outputs[key];
      const uri = packed[key];
      const prefix = "data:image/webp;base64,";
      if (pin?.sourceSha256 !== source_sha256 || typeof uri !== "string" ||
          !uri.startsWith(prefix)) throw Error("Unapproved WebP: " + key);
      const data = Buffer.from(uri.slice(prefix.length), "base64");
      if (digest(data) !== pin.sha256 || prefix + data.toString("base64") !== uri)
        throw Error("Corrupt WebP: " + key);
    }
    return packed;
  }
  await mkdir(cache, {recursive:true});
  const queue = [...inputs.values()];
  const optimized = new Map();
  const errors = [];
  async function worker() {
    while (queue.length) {
      const e = queue.shift();
      try {
        const input = sharp(await source(e), {limitInputPixels:4096 ** 2});
        const m = await input.metadata();
        if (!["png","webp"].includes(m.format) || (m.pages || 1) !== 1)
          throw Error("Unsupported raster: " + e.key);
        const data = await input.resize(112,112,{fit:"inside", withoutEnlargement:true})
          .webp({quality:90, alphaQuality:100, effort:5}).toBuffer();
        optimized.set(e.sha256, data);
      } catch (error) {
        errors.push(e.key + ": " + error.message);
      }
    }
  }
  await Promise.all(Array.from({length:10}, worker));
  if (errors.length) throw Error(errors.join("\n"));
  const images = {}, audit = {};
  for (const {key, source_sha256} of rows) {
    const data = optimized.get(source_sha256);
    images[key] = "data:image/webp;base64," + data.toString("base64");
    const pin = outputs[key];
    if (pin?.sourceSha256 !== source_sha256 || pin.sha256 !== digest(data))
      throw Error("Unexpected WebP output: " + key);
    audit[key] = pin;
  }
  await writeFile("generated/web-art.json", JSON.stringify(audit));
  console.log("WebsiteW1: %d keys, %d distinct sources verified", keys.size, optimized.size);
  return images;
}

if (process.argv[2] === "--verify-sources") {
  const registry = JSON.parse(await readFile("../WebsiteW0/asset-registry.json", "utf8"));
  const rebuilt = await webArt(registry, true);
  const shipped = await webArt(registry);
  if (Object.keys(shipped).some(k => shipped[k] !== rebuilt[k]))
    throw Error("Web pack is not reproducible");
}
