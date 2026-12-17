import test from "node:test";
import assert from "node:assert/strict";
import {editGoal as edit,openGoals as open,previewPlan} from "../src/progressionPlan.ts";
const add=(id,x={})=>({id,title:"Ручная цель",after:[],done:false,mode:"add",...x});
const g={id:"base",title:"Base",spend:{ticket:"2",glue:null},minimum:{ticket:"7"}};
const doc={schema:"kk.progress-plan/1",resources:[{id:"ticket",available:"8"},{id:"glue",available:null}],goals:[g],targets:["base"]};
const raw=JSON.stringify(doc),good=r=>{assert.equal(r.ok,true,JSON.stringify(r));return r};
test("manual goal: create a blank plan, append target, preserve validated source",()=>{
  const a=good(edit("",add("start")));const b=good(edit(a.json,add("final",{after:["start"]})));
  assert.deepEqual(good(open(b.json)).plan.targets,["start","final"]);
  assert.deepEqual(good(previewPlan(b.json)).goals.map(g=>g.status),["reviewable","dependencies"]);
  assert.equal(good(open(a.json)).plan.goals.length,1);
});
test("edit one field or cost without changing unrelated goals, minimums or other costs",()=>{
  for(const [mode,amount,want] of [["set","0","0"],["unknown","",null],["remove","",undefined]]){
    const r=good(edit(raw,add("base",{mode:"edit",cost:{resource:"ticket",mode,amount}})));const {plan}=good(open(r.json));
    assert.deepEqual(plan.targets,doc.targets);assert.deepEqual(plan.resources,doc.resources);
    assert.deepEqual(plan.goals[0].minimum,g.minimum);assert.equal(plan.goals[0].spend.glue,null);assert.equal(plan.goals[0].spend.ticket,want);
  }
  assert.deepEqual(JSON.parse(raw),doc);
});
test("never normalize invalid source or admit invalid edit, duplicate/cycle or mismatched completion",()=>{
  const both=good(edit(raw,add("finish",{after:["base"]}))).json;
  for(const [s,op,c] of [[raw,add("base"),"duplicate_goal"],[raw,add("absent",{mode:"edit"}),"missing_goal"],
    [both,add("base",{mode:"edit",after:["finish"]}),"cycle"],[both,add("finish",{mode:"edit",after:["base"],done:true}),"done_dependency"],
    [raw,add("next",{cost:{resource:"ticket",mode:"set",amount:"-1"}}),"quantity"],
    [raw,add("next",{cost:{resource:"wax",mode:"set",amount:"1"}}),"undeclared_resource"],
    ['{"schema":null,"schema":null}',add("next"),"duplicate_key"],['[{"Type":"Bees","Data":4}]',add("next"),"shape"]]){
    const r=edit(s,op);assert.equal(r.ok,false);assert.equal(r.code,c);
  }
});
