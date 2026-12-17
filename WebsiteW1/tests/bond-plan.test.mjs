import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { planBond } from "../src/bondPlan.ts";

// Use the original repository's single numeric table; do not evaluate data.js.
const raw = readFileSync(new URL("../../WebsiteW0/data.js", import.meta.url), "utf8");
const literal = /const bond\s*=\s*(\[[\d\s,]+\])\s*;/.exec(raw);
assert.ok(literal, "W0 levels table missing; verify catalog before changing the loader");
const levels = JSON.parse(literal[1].replace(/,\s*\]/, "]"));
const bee = (from, to, bees = 1, progress = 0) => ({from, to, bees, progress});
const plan = (groups, bonus = "0", owned = 0) => planBond(levels, groups, bonus, owned);
function ok(result) { assert.equal(result.ok, true, JSON.stringify(result.reason)); return result; }
function bad(result, reason) { assert.equal(result.ok, false); assert.equal(result.reason, reason); }

test("independent worked control and level anchors on KARTA's actual table", () => {
  const full = ok(plan([bee(10,12)]));
  assert.equal(full.bond, 3200000n);
  assert.equal(full.treats, 320000n);
  assert.equal(ok(plan([bee(1,15)])).treats, 3000000n);
  assert.equal(ok(plan([bee(21,22)])).bond, 4500000000000n);
});
test("partial progress is per bee and per current level, not lifetime progress", () => {
  const result = ok(plan([bee(2,3,2,35),bee(1,2,1)],"0",2));
  assert.equal(result.bond, 20n);
  assert.deepEqual(result.rows, [{bond:10n,treats:2n},{bond:10n,treats:1n}]);
  assert.equal(result.treats, 3n); assert.equal(result.buy, 1n);
  assert.equal(ok(plan([bee(2,2,1,39)], "20", 10)).buy, 0n);
  assert.equal(ok(plan([bee(1,2,1,9)], "0", 10)).treats, 1n);
});
test("rounds whole treats per bee before multiplying; exact decimal bonus, stock applied only once", () => {
  assert.equal(ok(plan([bee(2,3,2)], "20")).treats, 8n); // ceil(40/12)*2, not ceil(80/12)
  assert.equal(ok(plan([bee(10,12,50)], "20")).treats, 13333350n);
  for (const bonus of ["12.50","12,50"]) assert.equal(ok(plan([bee(3,4,2,20)],bonus)).treats, 32n);
  assert.equal(ok(plan([bee(1,22,50)], "0", 24999999999999)).buy, 1n);
});
test("fails closed on unknown tables, levels, counts, progress and unsupported inputs", () => {
  for (const table of [[],[1,10],[0,10,10],[0,10.5],[0,Number.MAX_SAFE_INTEGER+1]]) bad(planBond(table,[bee(1,2)],"0",0), "table");
  bad(plan([]), "groups"); bad(plan(Array(51).fill(bee(1,2))), "groups");
  for (const g of [bee(0,2),bee(2,1),bee(2,23),bee(1,2.5),bee(NaN,2)]) bad(plan([g]),"level");
  for (const g of [bee(1,2,0),bee(1,2,1.5),bee(1,2,51)]) bad(plan([g]),"count");
  bad(plan([bee(1,2,25),bee(2,3,26)]),"count");
  for(const g of [bee(2,3,1,40),bee(1,2,1,-1),bee(22,22,1,1),bee(1,2,1,NaN)]) bad(plan([g]),"progress");
  for (const b of ["-1","1e2","","0.001","1000.01","12,"]) bad(plan([bee(1,2)],b),"bonus");
  for (const n of [-1,0.5,NaN,Number.MAX_SAFE_INTEGER+1]) bad(plan([bee(1,2)],"0",n),"inventory");
  assert.equal(ok(plan([bee(22,22)])).treats,0n);
});
test("for all 231 level pairs the stated integer treats are sufficient and minimal", () => {
  let pairs = 0;
  for(let from=1;from<22;from++) for(let to=from+1;to<=22;to++) {
    pairs++;
    for (const [percent,bps] of [["0",0n],["20",2000n],["17.25",1725n]]) {
      const progress = Math.floor((levels[from]-levels[from-1])/3);
      const n = ok(plan([bee(from,to,1,progress)],percent)).treats;
      const demand = BigInt(levels[to-1]-levels[from-1]-progress)*10000n;
      const gain = 10n*(10000n+bps);
      assert.ok(n*gain>=demand && (n-1n)*gain<demand);
    }
  }
  assert.equal(pairs,231);
});
