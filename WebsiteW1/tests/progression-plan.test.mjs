import test from "node:test";
import assert from "node:assert/strict";
import { previewPlan, fromBeeMilestones } from "../src/progressionPlan.ts";
const goal = (id, x={}) => ({id, title:id, ...x});
const res = (id, available) => ({id, available});
const plan = (goals,resources=[],targets=[goals[goals.length-1]?.id]) => ({schema:"kk.progress-plan/1",resources,goals,targets});
const preview = p => previewPlan(JSON.stringify(p));
const good = r => { assert.equal(r.ok,true,JSON.stringify(r)); return r; };
const bad = (r,c) => { assert.equal(r.ok,false); assert.equal(r.code,c); };
test("diamond prerequisites counted once, author order breaks ties, minimum is not spending",()=>{
  const g=[goal("finish",{after:["left","right"],spend:{tickets:"2"}}),
    goal("right",{after:["base"],spend:{tickets:"3"}}),goal("left",{after:["base"],spend:{tickets:"4"}}),
    goal("base",{spend:{tickets:"5"},minimum:{tickets:"15"}})];
  const p=plan(g,[res("tickets","10")],["finish"]);
  const a=good(preview(p));
  assert.deepEqual(a.goals.map(x=>x.id),["base","right","left","finish"]);
  assert.deepEqual(a.goals.map(x=>x.status),["short","dependencies","dependencies","dependencies"]);
  assert.deepEqual(a.resources,[{id:"tickets",label:"tickets",available:"10",knownSubtotal:"14",total:"14",shortage:"4",shortageLowerBound:"4"}]);
  assert.deepEqual(good(previewPlan(a.json)),a);
  g[3].done=true;
  const b=good(preview(p)); assert.deepEqual(b.goals.map(x=>x.status),["done","reviewable","reviewable","dependencies"]);
  assert.equal(b.resources[0].total,"9");
});
test("manual known zero, unknown inventory and unknown cost remain distinct",()=>{
  const r=good(preview(plan([goal("one",{spend:{a:"5",b:"3",c:"0"}}),goal("two",{after:["one"],spend:{a:null}})],
      [res("a","3"),res("b",null),res("c","0")])));
  const [a,b,c]=r.resources;
  assert.equal(a.total,null); assert.equal(a.knownSubtotal,"5"); assert.equal(a.shortage,null); assert.equal(a.shortageLowerBound,"2");
  assert.equal(b.available,null); assert.equal(b.total,"3"); assert.equal(b.shortage,null);
  assert.equal(c.available,"0"); assert.equal(c.total,"0"); assert.equal(c.shortage,"0");
  assert.deepEqual(r.goals[0].short,["a"]);assert.deepEqual(r.goals[0].unknown,["b"]);
  assert.equal(good(preview(plan([goal("hold",{minimum:{a:"1"}})],[res("a",null)]))).goals[0].status,"unknown");
});
test("whole-plan shortage differs from individual affordability; exact integers above 2^53",()=>{
  const p=plan([goal("a",{spend:{wax:"900719925474099300001"}}),goal("b",{spend:{wax:"900719925474099300001"}})],
    [res("wax","900719925474099300002")],["a","b"]);
  const r=good(preview(p));assert.ok(r.goals.every(x=>x.status==="reviewable"));
  assert.equal(r.resources[0].total,"1801439850948198600002");assert.equal(r.resources[0].shortage,"900719925474099300000");
});
test("invalid references, cyclic graph, off-target goals and inconsistent completion rejected",()=>{
  bad(preview(plan([goal("a",{after:["z"]})])),"unknown_dependency");
  bad(preview(plan([goal("a",{after:["b"]}),goal("b",{after:["a"]})])),"cycle");
  bad(preview(plan([goal("a",{after:["a"]})])),"cycle");
  bad(preview(plan([goal("a"),goal("b")])),"outside_targets");
  bad(preview(plan([goal("a"),goal("b",{after:["a","a"]})])),"duplicate_reference");
  bad(preview(plan([goal("a"),goal("b",{done:true,after:["a"]})])),"done_dependency");
  bad(preview(plan([goal("a"),goal("a")])),"duplicate_goal");
  bad(preview(plan([goal("a")],[],["absent"])),"targets");
  bad(preview(plan([goal("a")],[res("r","0"),res("r","0")])),"duplicate_resource");
  bad(preview(plan([goal("a",{spend:{undeclared:"0"}})])),"undeclared_resource");
});
test("quantities, versions, goal IDs and schema reject coercion or unimplemented behavior",()=>{
  for(const x of [-1,0,1.5,true,"+1","-1","01","1e3","1.2","9".repeat(31),{}]){
    const r=preview(plan([goal("a")],[res("r",x)]));assert.equal(r.ok,false,JSON.stringify(x));
  }
  bad(preview({...plan([goal("a")]),schema:"kk.progress-plan/2"}),"version");
  bad(preview(plan([goal("__proto__")])),"id");
  bad(preview(plan([goal("a",{done:"yes"})])),"done");
  bad(preview(plan([goal("a",{command:"do not execute"})])),"shape");
  bad(preview(plan([goal("a",{after:null})])),"id_list");
  bad(preview(plan([goal("a",{title:" "})])),"label");
});
test("bounded and lossless raw parsing incl escaped duplicates; titles are inert",()=>{
  const p=JSON.stringify(plan([goal("a",{title:"[manual] Проверить 🍯"})]));
  good(previewPlan(p));
  bad(previewPlan(p.replace('"schema":','"schema":null,"\\u0073chema":')),"duplicate_key");
  bad(previewPlan(p.replace('"title":','"__proto__":{},"title":')),"key");
  bad(previewPlan(p.replace("Проверить","\\u202e")),"text");
  bad(previewPlan(p.replace("Проверить","\\ud800")),"text");
  bad(previewPlan(p+"x"),"json");bad(previewPlan("[".repeat(15)+"]".repeat(15)),"complexity");
  bad(previewPlan(p+" ".repeat(65536)),"size");
  const huge=Array.from({length:129},(_,i)=>goal("n"+i));bad(preview(plan(huge)),"goals");
});
test("legacy compatibility is one-way, passive, and explicit about unsupported native steps",()=>{
  for(const raw of [[{Type:"Bees",Data:1},{Type:"Bees",Data:50}],{Route:[{Type:"Bees",Data:3}]},{route:[{Type:"Bees",Data:3}]}]){
    const p=good(fromBeeMilestones(JSON.stringify(raw)));
    const r=good(previewPlan(p.json));assert.equal(r.resources[0].available,null);assert.equal(r.resources[0].total,"0");
    assert.equal(r.goals[0].status,"unknown");assert.ok(!p.json.includes('"Type"'));
  }
  for(const unsupported of [{Type:"Purchase",Data:"Example"},{Type:"Bees",Data:0},{Type:"Bees",Data:51},{Type:"Bees",Data:"3"}])
    bad(fromBeeMilestones(JSON.stringify([unsupported])),"native_milestone_only");
  bad(fromBeeMilestones('[{"Type":"Bees","Data":3,"Craft":true}]'),"shape");
  bad(fromBeeMilestones('{"route":[{"Type":"Bees","Data":3}],"settings":{}}'),"native_shape");
  bad(fromBeeMilestones('[]'),"native_size");
});
