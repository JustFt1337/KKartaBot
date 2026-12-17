const assert=require("node:assert/strict"), fs=require("node:fs"), vm=require("node:vm");
const code=["asset-registry","data","mutations","gear","hive"].map(name=>fs.readFileSync(name+".js","utf8")).join("\n");
const {hive,bees,coordinates,compatibleGear,validImportedMutation}=vm.runInNewContext(code+`
const assetByKey=new Map(kartaAssetRegistry.entries.map(e=>[e.key,e]));
({hive,bees,coordinates,compatibleGear,validImportedMutation})`);
assert.equal(new Set(hive.map((c,i)=>coordinates(c,i).key)).size,50);
for(const [i,name,key,left,top] of [
 [0,'Buoyant','C1,1',0,931],[40,'Puppy','C5,1',346,931],[9,'Baby','C1,10',0,49],
 [49,'Spicy','C5,10',346,49],[24,'Vector','C3,5',173,539]]){
 const c=coordinates(hive[i],i);
 assert.equal(bees[hive[i].type],name);
 assert.deepEqual([c.key,c.left,c.top],[key,left,top]);
}
assert.equal(coordinates({x:2,y:10},0).top,0);
for(const c of hive){
 assert.ok(validImportedMutation(c.mutation,c.value));
 assert.ok(!c.equip||compatibleGear(c,hive).some(g=>g.name===c.equip));
}
console.log("50 cells, five landmarks, explicit Atlas coordinates and sample eligibility passed");
