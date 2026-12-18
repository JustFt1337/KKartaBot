import {test} from 'node:test';
import assert from 'node:assert/strict';
import {solve} from '../src/progression2/solver.ts';
const goal=(id,x={})=>({id,title:id,priority:0,tree:'equipment',...x});
const sim=(gs,a={},allocations={})=>solve({version:2,goals:gs,allocations},{stock:{},reserve:{},facts:{},completed:[],...a});
test('parallel peers do not unlock next stage until both confirmed',()=>{
 const gs=[goal('a'),goal('b'),goal('c',{depends:{all:[{goal:'a'},{goal:'b'}]}})];
 assert.equal(sim(gs).c.status,'blocked');assert.equal(sim(gs,{completed:['a','b']}).c.status,'ready');
});
test('reservations are atomic and exact; shared stock cannot be spent twice',()=>{
 const gs=[goal('a',{cost:{h:'10000000000000000001',x:'1'}}),goal('b',{cost:{h:'10000000000000000001'}})];
 assert.equal(sim(gs,{stock:{h:'10000000000000000003',x:'0'},reserve:{h:'2'}}).b.status,'ready');
 const r=sim(gs,{stock:{h:'10000000000000000003',x:'1'},reserve:{h:'2'}},{b:{h:'10000000000000000001'}});assert.equal(r.a.status,'conflict');assert.equal(r.b.status,'ready');
 assert.equal(sim(gs).b.status,'unknown');
});
test('all members of overlapping cross-tree cycles identified, not downstream readers',()=>{
 const r=sim([goal('a',{depends:{any:[{goal:'b'},{goal:'c'}]}}),goal('b',{depends:{goal:'a'}}),goal('c',{depends:{goal:'b'}}),goal('d',{depends:{goal:'a'}})]);assert.deepEqual(Object.values(r).map(x=>x.status),['cycle','cycle','cycle','unknown']);
});
test('advanced stages supersede only by confirmed evidence; unknown SSA differs from absence',()=>{
 const gs=[goal('early',{supersededBy:['later']}),goal('later',{achieved:{fact:'advanced',equals:true}}),goal('hive',{depends:{fact:'ssa',equals:true}})];
 assert.equal(sim(gs,{facts:{advanced:true}}).early.status,'skipped');assert.equal(sim(gs).hive.status,'unknown');assert.equal(sim(gs,{facts:{ssa:false}}).hive.status,'blocked');
});
test('cross-tree references preserve unknown achievement evidence',()=>{
 const gs=[goal('ssa',{achieved:{fact:'ownedSSA',equals:true}}),goal('hive',{depends:{goal:'ssa'}})];
 assert.equal(sim(gs).hive.status,'unknown');assert.equal(sim(gs,{facts:{ownedSSA:false}}).hive.status,'blocked');
 assert.equal(sim(gs,{facts:{ownedSSA:true}}).hive.status,'ready');
});
