/** Independent W5 planner mathematics for synthetic six-node DAGs. No game/network. */
import assert from "node:assert/strict";
import {resolve} from "node:path";
import {pathToFileURL} from "node:url";
const {previewPlan}=await import(pathToFileURL(resolve(process.argv[2]??"WebsiteW1/src/progressionPlan.ts")));
const size=6, edges=[];
for(let i=0;i<size;i++) for(let j=0;j<i;j++) edges.push([i,j]);
const names=Array.from({length:size},(_,i)=>"goal"+i), qty=10n**29n;
const resources=[{id:"ticket",available:"11"},{id:"unknown-stock",available:null},{id:"threshold",available:"0"}];
let accepted=0, disconnected=0;
for(let mask=0;mask<2**edges.length;mask++) {
  const links=Array.from({length:size},()=>[]);
  edges.forEach(([i,j],k)=>{if(mask&(1<<k))links[i].push(j);});
  // Set of ancestors without reproducing the implementation's DFS.
  const closure=Array.from({length:size},(_,i)=>new Set([i]));
  for(let i=0;i<size;i++) for(const j of links[i]) for(const k of closure[j]) closure[i].add(k);
  const spend=names.map((_,i)=>qty+BigInt(i));
  const unknown=mask%2===1, final=size-1;
  const goals=names.map((id,i)=>({
    id,title:id,after:links[i].map(j=>names[j]), done:i===0,
    spend:{ticket:i===final&&unknown?null:spend[i].toString(),"unknown-stock":i?"0":"3"},
    minimum:{threshold:"1"},
  })).reverse();
  const actual=previewPlan(JSON.stringify({schema:"kk.progress-plan/1",targets:[names[final]],resources,goals}));
  if(closure[final].size!==size){
    assert.equal(actual.ok,false);
    assert.equal(actual.code,"outside_targets");
    disconnected++;
    continue;
  }
  assert.equal(actual.ok,true);
  accepted++;
  const cost=spend.slice(1,unknown?-1:undefined).reduce((a,b)=>a+b,0n);
  assert.deepEqual(actual.resources[0],{id:"ticket",label:"ticket",available:"11",
    knownSubtotal:cost.toString(),total:unknown?null:cost.toString(),
    shortage:unknown?null:(cost-11n).toString(),shortageLowerBound:(cost-11n).toString()});
  assert.equal(actual.resources[1].total,"0");
  assert.equal(actual.resources[1].shortage,null);
  assert.equal(actual.resources[2].total,"0");
  assert.equal(actual.resources[2].shortage,"0");
  const order=actual.goals.map(g=>g.id);
  for(const g of actual.goals){
    const i=names.indexOf(g.id);
    for(const parent of links[i]) assert.ok(order.indexOf(names[parent])<order.indexOf(g.id));
    const waiting=links[i].filter(j=>j!==0).map(j=>names[j]);
    assert.deepEqual(g.waitingFor,waiting);
    assert.equal(g.status,i===0?"done":waiting.length?"dependencies":"short");
  }
}
assert.equal(accepted+disconnected,32768);
console.log("PASS",accepted,"valid DAGs,",disconnected,"disconnected graphs, exact shared budget, unknown lower bound and non-consuming threshold");
