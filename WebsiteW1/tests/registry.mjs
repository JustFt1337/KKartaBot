import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { resolver } from "../src/registry.ts";
const read = f => JSON.parse(readFileSync(new URL(f, import.meta.url)));
const {entries} = read("../../WebsiteW0/asset-registry.json");
const keys = new Set(entries.filter(x => x.visualStatus !== "conflict").map(x => x.key));
const lookup = resolver(entries);
const avatars = Object.keys(read("../../kk/avatars.json"));
assert.equal(avatars.length, 71);
for (const key of [...avatars, ...Object.keys(read("../review-pins.json"))]) {
  const id = key.replace(/^model:/, "");
  assert(keys.has(id) && lookup(id) === id, id);
}
assert.equal(lookup("item:Royal_Jelly"), "item:Royal Jelly");
assert.equal(lookup("field:CloverField"), "field:Clover Field");
assert.equal(lookup("npc:StickBug"), "npc:Stick Bug");
assert.equal(lookup("item:StickBug"), "item:StickBug");
const conflict = resolver(["A", "B"].map(name => ({key:"item:"+name, name, aliases:["shared", null]})));
assert.equal(conflict("item:shared"), "item:shared");
