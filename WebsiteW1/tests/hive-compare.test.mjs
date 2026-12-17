import test from "node:test";
import assert from "node:assert/strict";
import {compareManualDrafts} from "../src/hiveCompare.ts";
const cell=(d={})=>({type:0,level:2,gift:false,mutation:"",value:0,equip:"",...d});
const fresh=()=>Array.from({length:50},()=>cell());
const compare=(a,b)=>{const d=compareManualDrafts(a,b,46);assert.equal(d.ok,true);return d;};
test("compare all local slot dimensions without mistaking zero change for missing data",()=>{
  const a=fresh(),b=fresh();
  assert.equal(compare(a,b).slots.length,0);
  a[1]=cell({gift:true,mutation:"speed",value:2});
  b[0]=cell({type:3,level:3,gift:true,mutation:"energy",value:20,equip:"Bandage"});
  b[1]=cell({mutation:"speed",value:3});
  const d=compare(a,b);assert.equal(d.slots.length,2);
  assert.deepEqual(d.byField,{bee:1,level:1,gifted:2,mutation:2,beequip:1});
  assert.deepEqual(d.species,[{type:0,from:50,to:49},{type:3,from:0,to:1}]);
  assert.equal(d.giftedBefore,1);assert.equal(d.giftedAfter,1);
  assert.deepEqual(d.training,[]); // New species with a higher level is not a training cost.
});
test("same species swapped across slots remains two changes even when total composition is identical",()=>{
  const a=fresh(),b=fresh();a[0]=cell({type:1});b[1]=cell({type:1});
  const d=compare(a,b);assert.deepEqual(d.slots.map(s=>s.index),[0,1]);assert.deepEqual(d.species,[]);
});
test("exports additive increases only, grouping identical target ranges without mixing them",()=>{
  const a=fresh(),b=fresh();b[1]=cell({level:3});b[2]=cell({level:3});b[3]=cell({level:5});b[4]=cell({level:1});b[5]=cell({type:2,level:4});
  assert.deepEqual(compare(a,b).training,[{from:2,to:3,bees:2,progress:0},{from:2,to:5,bees:1,progress:0}]);
});
test("partial/incompatible inputs are rejected rather than filled in",()=>{
  const a=fresh();assert.equal(compareManualDrafts(a,a.slice(1),2).ok,false);
  for(const d of [{type:46},{level:0},{level:23},{gift:null},{value:NaN}]){
    const b=fresh();b[0]=cell(d);assert.equal(compareManualDrafts(a,b,46).ok,false);
  }
  assert.equal(compareManualDrafts(a,Array(50),46).ok,false);
});
