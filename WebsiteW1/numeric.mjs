import assert from "node:assert/strict";
import { compactDecimal, exactDecimal } from "./src/live-format.ts";
import { validCounter } from "./src/snapshot-values.ts";

for (const [i, unit] of ["K","M","B","T","Qa","Qi","Sx","Sp","Oc","No","Dc"].entries()) {
  const digits="1"+"000".repeat(i+1);
  assert.equal(compactDecimal(digits,"en"),"1 "+unit);
}
assert.equal(compactDecimal("32270000000","en"),"32.27 B");
assert.equal(compactDecimal("-999995","ru"),"-1 M");
assert.equal(compactDecimal("3599999999999999999999999999996400","en"),"3.6 Dc");
assert.equal(exactDecimal("9007199254740993.1234567890123456789","en"),"9,007,199,254,740,993.1234567890123456789");
for (const x of ["0",0,32270000000,"9".repeat(30)]) assert.ok(validCounter(x));
for (const x of ["01", "1e10", -1, 2**53, "9".repeat(31)]) assert.ok(!validCounter(x));
