const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const scripts = ["asset-registry", "data", "mutations", "gear"]
  .map(name => fs.readFileSync(path.join(__dirname, "..", name + ".js"), "utf8"));
const {gearRules, compatibleGear, bees, assetByKey} = vm.runInNewContext(
  scripts.join("\n") + `
    const assetByKey = new Map(kartaAssetRegistry.entries.map(e => [e.key, e]));
    ({gearRules, compatibleGear, bees, assetByKey})
  `
);
const cell = (bee, level = 20, gift = false, mutation = "") =>
  ({ type: bees.indexOf(bee), level, gift, mutation, equip: "" });
const can = (name, b, others = []) =>
  compatibleGear(b, [b, ...others]).some(g => g.name === name);

const registry = [...assetByKey.values()].filter(e => e.category === "Beequips");
assert.equal(registry.length, 41);
assert.deepEqual(new Set(Array.from(gearRules, g => g.name)), new Set(registry.map(e => e.name)));
for (const rule of gearRules) {
  const {name, level, limit} = rule;
  assert.ok(assetByKey.get("beequip:" + name)?.assetId, name);
  for (const type of rule.types?.split(" ") ?? []) assert.ok(bees.includes(type), type);
  const target = bees.map(bee =>
    cell(bee, level, true, rule.mutation === "Convert Amount" ? "convert" : "energy")
  ).find(b => can(name, b));
  assert.ok(target, name);
  assert.ok(!can(name, {...target, level: level - 1}), name);
  target.equip = name;
  const otherSlots = Array.from({length: limit}, () => ({...target}));
  assert.ok(!can(name, target, otherSlots), name);
  assert.ok(can(name, target, otherSlots.slice(1)), name);
}

assert.ok(can("Bubble Light", cell("Spicy", 8, false, "energy")));
assert.ok(!can("Bubble Light", cell("Spicy", 8, true, "attack")));
assert.ok(!can("Bubble Light", cell("Spicy", 8)));
assert.ok(!can("Bubble Light", cell("Spicy", 7, true, "energy")));
assert.ok(can("Pink Eraser", cell("Basic", 12, false, "convert")));
assert.ok(can("Pink Eraser", cell("Basic", 12, false, "convertPct")));
assert.ok(!can("Pink Eraser", cell("Basic", 12, false, "instant")));
assert.ok(!can("Demon Talisman", cell("Demon")));
assert.ok(!can("Demon Talisman", cell("Demon", 20, true, "unknown")));
assert.ok(can("Demon Talisman", cell("Demon", 13, false, "crit")));
assert.ok(!can("Demon Talisman", cell("Spicy", 20, true, "crit")));
assert.ok(!can("Snow Tiara", cell("Windy")));
assert.ok(can("Snow Tiara", cell("Windy", 12, true)));
assert.ok(!can("Snow Tiara", cell("Basic", 12, true)));
assert.ok(can("Icicles", cell("Vicious")));
assert.ok(!can("Icicles", cell("Cobalt")));
assert.ok(can("Camo Bandana", cell("Bomber")));
assert.ok(!can("Camo Bandana", cell("Basic")));
assert.ok(can("Poinsettia", cell("Windy")));
assert.ok(!can("Poinsettia", cell("Precise")));
assert.ok(can("Paperclip", cell("Demo")));
assert.ok(!can("Paperclip", cell("Bear")));
assert.ok(!can("Thumbtack", cell("Cool")));
assert.ok(can("Thumbtack", cell("Rad")));
assert.equal(compatibleGear(cell("Basic"), Array(15).fill({equip: "Other"})).length, 0);
assert.equal(compatibleGear(cell("Basic"), [{equip: "Thimble"}], 1).length, 0);
assert.equal(compatibleGear(cell("Unknown"), []).length, 0);
console.log("41 Beequip rules, level boundaries, limits, case and eligibility passed");
