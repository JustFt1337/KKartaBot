import {test} from 'node:test';
import assert from 'node:assert/strict';
import {build} from 'esbuild';
const {outputFiles} = await build({stdin:{
  contents:"export * from './src/progression2/persistence';export * from './src/progression2/seed';export * from './src/progression2/observed';",
  resolveDir:new URL('../',import.meta.url).pathname
},bundle:true,format:'esm',write:false});
const {parseStudio,serializeStudio,saveStudio,loadStudio,loadPreviousStudio,importLegacy,seedAccount,seedPlan,evaluateStudio}=
  await import('data:text/javascript;base64,'+Buffer.from(outputFiles[0].contents).toString('base64'));
const sample=()=>({schema:'kk.progression/2',revision:1,title:'Example',plan:seedPlan(),account:seedAccount()});
test('fresh strategy round-trips exact values and needs a second petal',()=>{
  let s=sample();
  assert.deepEqual(parseStudio(serializeStudio(s)),s);
  const x=evaluateStudio(s);
  assert.equal(x['petal-belt'].status,'ready');
  assert.equal(x['petal-wand'].status,'conflict');
  assert.equal(x['second-petal'].status,'blocked');
  assert.equal(x['hive-early'].status,'skipped');
  assert.equal(x['hive-blue'].status,'blocked');
  s.account.facts['milestone:supreme-star']=true;
  assert.equal(evaluateStudio(s)['hive-blue'].status,'ready');
});
test('confirmed goal reopens reward without assuming purchases from a simulation',()=>{
  const s=sample();s.account.completed.push('petal-belt');
  assert.equal(evaluateStudio(s)['second-petal'].status,'ready');
  assert.equal(evaluateStudio(s)['diamond-mask'].status,'blocked');
});
test('rejects duplicate keys, dangerous keys, bad references and unaudited number syntax',()=>{
  const s=sample();
  assert.throws(()=>parseStudio(serializeStudio(s).replace('"title": "Example"','"title":"x","title":"Example"')));
  assert.throws(()=>parseStudio(serializeStudio(s).replace('"Treat": "2000"','"__proto__":"10","Treat":"2000"')));
  s.plan.goals[0].depends={goal:'does-not-exist'};
  assert.throws(()=>serializeStudio(s));
  delete s.plan.goals[0].depends;s.account.stock.Honey='1e16';
  assert.throws(()=>serializeStudio(s));
});
test('retains previous saved version, keeps old saves, and imports abstract goals only as custom',()=>{
  const kv=new Map();
  globalThis.localStorage={getItem:k=>kv.get(k)??null,setItem:(k,v)=>kv.set(k,v)};
  const legacy=JSON.stringify({schema:'kk.studio/1',nodes:[
      {id:'h',data:{name:'Claim diamond egg',done:false}},
      {id:'q',data:{name:'Review Black Bear',done:true}},
    ],edges:[{source:'q',target:'h'}]});
  kv.set('kk.studio.slot.0',legacy);
  const imported=importLegacy(legacy);
  assert.equal(imported.plan.goals[0].tree,'custom');
  assert.deepEqual(imported.plan.goals[0].depends,{all:[{goal:'q'}]});
  assert.deepEqual(imported.account.completed,['q']);
  assert.deepEqual(loadStudio(),imported);
  const s=sample();
  saveStudio(s);saveStudio({...s,revision:2,title:'Updated'});
  assert.equal(loadStudio().revision,2);assert.deepEqual(loadPreviousStudio(),s);
  assert.equal(kv.get('kk.studio.slot.0'),legacy);
});
