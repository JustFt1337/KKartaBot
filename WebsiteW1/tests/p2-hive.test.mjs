import {test} from 'node:test';
import assert from 'node:assert/strict';
import {build} from 'esbuild';
const {outputFiles}=await build({stdin:{contents:"export * from './src/progression2/hive';export * from './src/hiveCodec';",resolveDir:new URL('../',import.meta.url).pathname},bundle:true,format:'esm',write:false});
const {assessHive,encodeManualHive}=await import('data:text/javascript;base64,'+Buffer.from(outputFiles[0].contents).toString('base64'));
const cell=(type=0,level=5,gift=false)=>({type,level,gift,mutation:'',value:0,equip:''});
const arr=(fn)=>Array.from({length:50},(_,i)=>fn(i));
test('higher levels preserve target; absent snapshot unknown; moved protected bee blocks',()=>{
 const a=arr(i=>cell(i%2)), d={target:encodeManualHive(a)};
 assert.equal(assessHive(d,null).state,'unknown');
 assert.equal(assessHive(d,arr(i=>cell((i+1)%2,15,true))).state,'met');
 assert.equal(assessHive({...d,locked:[0],tolerance:49},arr(i=>cell((i+1)%2,15,true))).state,'protected');
});
test('one actual bee cannot meet two requirements; gifted and tolerance are explicit',()=>{
 const d={target:encodeManualHive(arr(i=>cell(i<2?1:0,5,i<2))),swapFrom:1,swapTo:2};
 const c=arr(i=>cell(i===0?2:0,5,i===0));assert.equal(assessHive(d,c).matched,49);assert.equal(assessHive(d,c).state,'short');assert.equal(assessHive({...d,tolerance:1},c).state,'met');
});
