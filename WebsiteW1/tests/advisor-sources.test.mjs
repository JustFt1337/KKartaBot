import test from "node:test";
import assert from "node:assert/strict";

import {bees} from "../generated/rules.js";
import {auditBlueDraft,ruleBase,ruleRevision} from "../src/advisorSources.ts";
const cell=name=>({type:bees.indexOf(name)});
const draft=(parts={})=>{
  const cells=Object.entries(parts).flatMap(([name,n])=>Array.from({length:n},()=>cell(name)));
  return [...cells,...Array.from({length:50-cells.length},()=>cell("Basic"))];
};
test("distinguish actual bee counts from community-rule units using KARTA names",()=>{
  const audit=auditBlueDraft(draft({Music:3,Looker:5,Commander:1,Shocked:7,Hasty:2,Ninja:4,Exhausted:3}),bees);
  assert.ok(audit);
  assert.deepEqual(Object.fromEntries(audit.map(r=>[r.rule.key,[r.bees,r.units]])),{
    focus:[9,5],melody:[3,3],haste:[13,3],"token-link":[13,5],
  });
  assert.deepEqual(audit[0].contributors.find(e=>e.bee==="Looker"),{bee:"Looker",weight:"presence",bees:5,units:1});
});
test("true zero in a complete draft; no data if entire draft or known catalog is missing",()=>{
  assert.equal(auditBlueDraft(draft(),bees).every(r=>r.bees===0&&r.units===0),true);
  assert.equal(auditBlueDraft(draft().slice(1),bees),null);
  const bad=draft();bad[0].type=-1;assert.equal(auditBlueDraft(bad,bees),null);
  assert.equal(auditBlueDraft(draft(),bees.filter(n=>n!=="Music")),null);
  assert.equal(auditBlueDraft(draft(),[...bees,bees[0]]),null);
});
test("every rule references immutable same-source provenance",()=>{
  assert.match(ruleRevision,/^[a-f0-9]{40}$/);assert.ok(ruleBase.includes("/blob/"+ruleRevision+"/"));
  for (const {rule} of auditBlueDraft(draft(),bees)) assert.match(rule.lines,/^L\d+-L\d+$/);
});
