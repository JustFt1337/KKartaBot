const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const code = fs.readFileSync(require.resolve("../mutations.js"), "utf8");
const { mutations, valid } = vm.runInNewContext(
  code + "\n({mutations,valid:validImportedMutation})",
);
const rules = Object.fromEntries(mutations.map(m => [m.key, m]));
assert.equal(Object.keys(rules).length, 11);
assert.equal(mutations.filter(m => !m.unit).length, 4);
for (const rule of mutations) {
  const { key, min, initial, max } = rule;
  assert.equal(rule.values(1).at(-1), initial);
  assert.equal(rule.values(25).at(-1), max);
  assert.equal(rule.values(0).length + rule.values(26).length, 0);
  assert.ok(!valid(key, min - 1) && !valid(key, max + 1) && !valid(key, min + 0.5));
  let prev = initial;
  for (let level = 1; level <= 25; ++level) {
    const choices = rule.values(level, "Spicy");
    assert.ok(choices.at(-1) >= prev);
    prev = choices.at(-1);
    choices.forEach((v, i) => {
      assert.equal(v, min + i);
      assert.ok(valid(key, v));
    });
  }
}
assert.ok(!rules.attack.values(13, "Baby").includes(2));
assert.ok(rules.attack.values(14, "Baby").includes(2));
assert.ok(rules.energy.values(1, "Photon").includes(30));
assert.ok(!rules.ability.values(21).includes(5));
assert.ok(rules.ability.values(22).includes(5));
assert.ok(valid("ability", 5) && valid("attack", 2));
assert.ok(!valid("attack", "1") && !valid("unknown", 1));
assert.ok(valid("", null) && !valid("", 1));
console.log("Mutation checks passed · 11 modifiers × 25 levels, roll edges and imports");
