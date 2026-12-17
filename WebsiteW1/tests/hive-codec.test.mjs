import test from "node:test";
import assert from "node:assert/strict";
import {bees,sample} from "../generated/rules.js";
import {encodeManualHive,decodeManualHive,hiveFileLimit} from "../src/hiveCodec.ts";
const base=()=>JSON.parse(encodeManualHive(sample()));
function decode(v){return decodeManualHive(JSON.stringify(v));}
const plain=()=>Array.from({length:50},(_,i)=>({type:i%bees.length,level:i%22+1,gift:i%2===0,mutation:"",value:0,equip:""}));
test("lossless manual draft export for real W0 demo and every kind of bee; no extra cell metadata emitted",()=>{
  for(const cells of [sample(),plain()]){
    const raw=encodeManualHive(cells);assert.ok(raw.length<hiveFileLimit);
    const r=decodeManualHive("\uFEFF"+raw);assert.equal(r.ok,true);assert.deepEqual(r.cells,cells);
    assert.deepEqual(decodeManualHive(JSON.stringify(JSON.parse(raw))).cells,cells);
    r.cells[0].level=99;assert.notEqual(cells[0].level,99);
  }
  const cells=plain();cells[0].unrelated="DO_NOT_EXPORT";
  assert.ok(!encodeManualHive(cells).includes("DO_NOT_EXPORT"));
});
test("reject unlike schemas and catalogs, unknown fields, missing slots and malformed cells",()=>{
  for(const [reason,change] of [
    ["schema",v=>v.schema="next"],["schema",v=>v.profile="x"],["catalog",v=>v.species.reverse()],
    ["slots",v=>v.cells.pop()],["cell",v=>v.cells[0]=null],["cell",v=>v.cells[0].type=-1],
    ["cell",v=>v.cells[0].type=bees.length],["cell",v=>v.cells[0].level=23],
    ["cell",v=>v.cells[0].gift=1],["cell",v=>v.cells[0].tag="extra"],
    ["mutation",v=>v.cells[0].mutation="unknown"],["mutation",v=>v.cells[0].value=900],
    ["gear",v=>v.cells[0].equip="unknown item"]
  ]){
    const v=base();change(v);const r=decode(v);assert.equal(r.ok,false);assert.equal(r.reason,reason);
  }
});
test("accept a previously stored global mutation value; reject a fourth capped Beequip",()=>{
  const v=base();v.cells=plain();
  Object.assign(v.cells[0],{level:1,mutation:"attack",value:2});assert.equal(decode(v).ok,true);
  for(let i=0;i<4;i++)Object.assign(v.cells[i],{level:20,equip:"Bandage"});
  assert.equal(decode(v).reason,"gear");
});
test("bounded UTF-8 bytes, invalid JSON, duplicate keys and noncanonical numeric spellings",()=>{
  assert.equal(decodeManualHive("а".repeat(16500)).reason,"size");
  assert.equal(decodeManualHive("[").reason,"json");
  const canonical=JSON.stringify(base());
  assert.equal(decodeManualHive(canonical.replace('"cells":','"cells":[],"cells":')).reason,"form");
  assert.equal(decodeManualHive(canonical.replace('"level":20','"level":2e1')).reason,"form");
  assert.equal(decodeManualHive(canonical).ok,true);
});
