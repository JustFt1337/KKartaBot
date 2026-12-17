import assert from "node:assert/strict";
import {observedCoverage as cov} from "./src/observed-coverage.ts";
const cases=[
  [undefined,"unknown"],[null,"unknown"],["0","zero","0%"],["0E-12","zero","0%"],
  ["1","full","100%"],["1.000","full","100%"],["1.0E-1","partial","10%"],
  ["0.12512","partial","12.5%"],["1E-12","partial","<0.1%"],
  ["0.9999999999999999999999999999999999999999","partial",">99.9%"],
  ["1.0000000000000000000001","invalid"],["-0.1","invalid"],["","invalid"],
  ["1\n","invalid"],["NaN","invalid"],["Infinity","invalid"],["99e100","invalid"],
  [0,"invalid"],[true,"invalid"],[{},"invalid"],
];
for(const [raw,state,share] of cases){
  assert.deepEqual(cov(raw,"en"),share===undefined?{state}:{state,share});
}
assert.match(cov("0.125","ru").share,/12,5\s*%/);
console.log(`Observed coverage: ${cases.length} boundary/schema cases and Russian locale check passed`);
