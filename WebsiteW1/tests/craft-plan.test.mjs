import test from "node:test";
import assert from "node:assert/strict";
import {recipe,stockNames} from "../generated/rules.js"; // node WebsiteW1/prepare.mjs (from WebsiteW1) or npm run build
import {fromKartaCatalog,planCraft} from "../src/craftPlan.ts";
const catalog=fromKartaCatalog(stockNames,recipe);
const supply=o=>new Map(Object.entries(o));
const g=(item,quantity=1)=>({item,quantity});
const run=(goals,stock={},queue={},external=[])=>planCraft(catalog,goals,supply(stock),supply(queue),new Set(external));
function ok(r){assert.equal(r.ok,true,r.reason);return r;}
function line(r,item){const row=r.lines.find(v=>v.item===item);assert.ok(row,item);return row;}
const spec=(ingredients,output=1,minutes=5)=>({ingredients:Object.entries(ingredients),output,minutes});
test("real KARTA recipe table: registered products, basic fruit amounts and nonzero Gumdrops time",()=>{
  assert.equal(catalog.size,6);
  for(const [item,fruit] of [["Oil","Sunflower Seed"],["Enzymes","Pineapple"],["Red Extract","Strawberry"],["Blue Extract","Blueberry"]]){
    const r=ok(run([g(item,2)]));assert.equal(r.minutes,10n);
    assert.equal(line(r,fruit).external,100n);assert.equal(line(r,"Royal Jelly").external,20n);
  }
  const gum=ok(run([g("Gumdrops")]));assert.equal(gum.minutes,5n);
  for(const fruit of ["Blueberry","Strawberry","Pineapple"])assert.equal(line(gum,fruit).external,3n);
  const glue=ok(run([g("Glue")]));assert.equal(glue.minutes,255n);
  assert.equal(line(glue,"Gumdrops").batches,50n);assert.equal(line(glue,"Royal Jelly").external,10n);
  for(const fruit of ["Blueberry","Strawberry","Pineapple"])assert.equal(line(glue,fruit).external,150n);
});
test("multi-goal shared stock and queue are counted once at each dependency",()=>{
  const goals=[g("Glue",2),g("Gumdrops",20)];
  const stock={Glue:1,Gumdrops:10,Blueberry:8},queue={Gumdrops:5};
  const r=ok(run(goals,stock,queue));
  assert.equal(r.minutes,280n);assert.equal(line(r,"Gumdrops").required,70n);
  assert.equal(line(r,"Gumdrops").batches,55n);assert.equal(line(r,"Blueberry").external,157n);
  assert.equal(line(r,"Gumdrops").fromQueue,5n);assert.equal(line(r,"Glue").fromStock,1n);
  assert.deepEqual(run([...goals].reverse(),stock,queue),r);
  assert.deepEqual(run([g("Glue"),g("Glue"),g("Gumdrops",20)],stock,queue),r);
});
test("external supply still displays missing ingredients, queue does not add more Blender work",()=>{
  const r=ok(run([g("Glue")],{Gumdrops:5},{Gumdrops:4},["Gumdrops"]));
  assert.equal(r.minutes,5n);assert.equal(line(r,"Gumdrops").external,41n);
  assert.equal(r.lines.some(x=>x.item==="Blueberry"),false);
  const covered=ok(run([g("Glue",2)],{Glue:1},{Glue:8}));
  assert.equal(covered.minutes,0n);assert.equal(covered.lines.length,1);assert.equal(line(covered,"Glue").fromQueue,1n);
});
test("diamond dependencies pool demand BEFORE batch rounding and preserve surplus",()=>{
  const cat=new Map([["P",spec({S:1})],["Q",spec({S:2})],["S",spec({Raw:3},4)]]);
  const m=new Map();const r=ok(planCraft(cat,[g("P"),g("Q")],m,m));
  assert.equal(line(r,"S").batches,1n);assert.equal(line(r,"S").surplus,1n);assert.equal(line(r,"Raw").external,3n);
  assert.equal(r.minutes,15n);
});
test("refuse invalid catalog, cycles, unknown goals and corrupt inventory",()=>{
  for(const cat of [new Map(),new Map([["A",spec({B:0})]]),new Map([["A",spec({B:1},0)]]),new Map([["A",spec({B:1},1,-1)]])])
    assert.equal(planCraft(cat,[g("A")],new Map(),new Map()).reason,"catalog");
  assert.equal(planCraft(new Map([["A",spec({B:1})],["B",spec({A:1})]]),[g("A")],new Map(),new Map(),new Set(["B"])).reason,"cycle");
  assert.equal(fromKartaCatalog(stockNames,{...recipe,Glue:null}).size,0);
  assert.equal(fromKartaCatalog(stockNames,{...recipe,New:{"8":1}}).size,0);
  assert.equal(fromKartaCatalog(stockNames,{...recipe,Glue:{"999":1}}).size,0);
  for(const goals of [[],[g("Unknown")],[g("Oil",0)],[g("Oil",1.3)],[g("Oil",1000001)]])assert.equal(run(goals).reason,"goal");
  for(const stock of [{Unknown:1},{Gumdrops:-1},{Gumdrops:NaN}])assert.equal(run([g("Glue")],stock).reason,"inventory");
  assert.equal(run([g("Glue")],{},{Blueberry:1}).reason,"queue");
  assert.equal(run([g("Glue")],{},{},["Blueberry"]).reason,"skip");
});
test("stock and time conservation across 150 small manual scenarios",()=>{
  for(let n=1;n<=5;n++)for(let glue=0;glue<5;glue++)for(let gums=0;gums<6;gums++){
    const r=ok(run([g("Glue",n),g("Gumdrops",3)],{Glue:glue,Gumdrops:gums},{Gumdrops:1}));
    const newGlue=Math.max(0,n-glue),newGums=Math.max(0,newGlue*50+3-gums-1);
    assert.equal(r.minutes,BigInt(5*(newGlue+newGums)));
    const jelly=r.lines.find(x=>x.item==="Royal Jelly");
    assert.equal(jelly?.external||0n,BigInt(10*newGlue));
    for(const row of r.lines)assert.equal(row.required,row.fromStock+row.fromQueue+row.missing);
  }
});
import {blenderCatalog} from "../src/blenderCatalog.ts";
test("reviewed extension: twenty Blender formulas and eight shop goals; shared-stock Petal Wand oracle",()=>{
  const all=blenderCatalog(catalog);
  assert.equal(all.size,28);
  assert.equal([...all.values()].filter(r=>r.minutes===5).length,20);
  const r=ok(planCraft(all,[g("Petal Wand")],new Map(),new Map()));
  for(const [k,n] of Object.entries({"Honey":1500000000,"Pineapple":31250,"Strawberry":20625,"Blueberry":20625,"Magic Bean":55,"Royal Jelly":3125,"Spirit Petal":1}))
    assert.equal(line(r,k).external,BigInt(n),k);
  assert.equal(line(r,"Petal Wand").minutes,0n);
  const p=ok(planCraft(all,[g("Gummyballer",1000000)],new Map(),new Map()));
  assert.equal(line(p,"Honey").external,10000000000000000000n);
});

test("Petal Belt and Cobalt Guard require one shared stock of Glitter and independently documented costs",async()=>{
 const {blenderCatalog,gear}=await import("../src/blenderCatalog.ts");
 assert.deepEqual(gear["Petal Belt"][1],{"Spirit Petal":1,"Star Jelly":25,Glitter:50,Glue:100,Honey:15000000000});
 const out=ok(planCraft(blenderCatalog(catalog),[g("Petal Belt"),g("Cobalt Guard")],supply({Glitter:60,"Star Jelly":25}),supply({Glitter:8}),new Set(["Glitter"])));
 const x=line(out,"Glitter"); assert.deepEqual([x.required,x.fromStock,x.fromQueue,x.external],[75n,60n,8n,7n]);
 assert.equal(line(out,"Honey").required,15200000000n);
});
