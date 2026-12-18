import test from 'node:test';
import assert from 'node:assert/strict';
import {makeMilestone,pauseUntil,changeMode} from '../src/progression2/quests.ts';
test('SSR generator access never completes a Supreme Star Amulet goal',()=>{
 const g=makeMilestone('supreme-star','ssa');assert.notDeepEqual(g.depends,g.achieved);assert.equal(g.achieved.fact,'milestone:supreme-star');
});
test('second petal can wait for equipment without replacing its own prerequisites',()=>{
 const g={...makeMilestone('spirit-petal-2','second'),depends:{goal:'first'}};
 const paused=pauseUntil(g,'belt');assert.deepEqual(paused.depends,{all:[{goal:'first'},{goal:'belt'}]});
 assert.deepEqual(pauseUntil(paused,'wand').depends,{all:[{goal:'first'},{goal:'wand'}]});
 assert.deepEqual(pauseUntil(paused,'').depends,g.depends);assert.equal(changeMode(paused,'focused').priority,90);
 assert.deepEqual(pauseUntil({...paused,details:{...paused.details,pauseBase:'untrusted'}},'').depends,g.depends);
});
import {questSteps} from '../src/progression2/quests.ts';
test('NPC chain names terminate at the selected reward; numbering is chain-local',()=>{
 assert.equal(questSteps('black-diamond-egg')[19],'Quest Of Legends');
 assert.deepEqual(questSteps('spirit-petal-2').slice(0,10),questSteps('spirit-petal-1'));
 assert.equal(questSteps('spirit-petal-2')[19],'Tickle The Wind');
});
