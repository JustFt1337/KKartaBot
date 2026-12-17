import test from "node:test";
import assert from "node:assert/strict";
import {startDraft,editDraft,historyLimit} from "../src/hiveDraft.ts";
const cell=(level=1)=>({type:0,level,gift:false,mutation:"",value:0,equip:""});
const apply=(state,cells,index)=>editDraft(state,{type:"apply",cells,index});
const act=(s,type)=>editDraft(s,{type});
test("selection and identical content do not consume history or destroy redo",()=>{
  let s=startDraft([cell(),cell()]),changed=apply(s,[cell(2),cell()]);
  s=act(changed,"undo"); s=editDraft(s,{type:"select",index:1});
  s=apply(s,[cell(),cell()],0);
  assert.equal(s.past.length,0); assert.equal(s.future.length,1);
  assert.deepEqual(act(s,"redo").current.cells,changed.current.cells);
});
test("replays entire edit and selected slot, including changes to multiple fields",()=>{
  let s=editDraft(startDraft([cell(),cell()]),{type:"select",index:1});
  const altered={...cell(3),gift:true,mutation:"speed",value:2,equip:"demo"};
  const changed=apply(s,[cell(),altered]);
  s=editDraft(changed,{type:"select",index:0});
  s=act(s,"undo");assert.equal(s.current.selected,1);assert.deepEqual(s.current.cells[1],cell());
  s=act(s,"redo");assert.equal(s.current.selected,1);assert.deepEqual(s.current.cells[1],altered);
  s=apply(act(s,"undo"),[cell(7),cell()]);assert.equal(s.future.length,0);assert.equal(act(s,"redo"),s);
});
test("history has hard bounds; caller edits do not mutate a captured frame",()=>{
  const initial=[cell()];let s=startDraft(initial);initial[0].level=99;assert.equal(s.current.cells[0].level,1);
  const input=[cell(2)];s=apply(s,input);input[0].level=98;assert.equal(s.current.cells[0].level,2);
  for(let i=3;i<=52;i++)s=apply(s,[cell(i)]);
  assert.equal(s.past.length,historyLimit);
  for(let i=0;i<60;i++)s=act(s,"undo");
  assert.equal(s.current.cells[0].level,52-historyLimit);assert.equal(s.future.length,historyLimit);
  for(let i=0;i<60;i++)s=act(s,"redo");
  assert.equal(s.current.cells[0].level,52);assert.equal(s.future.length,0);
});
test("partial replacements and invalid selections are not edits",()=>{
  const s=startDraft([cell(),cell()]);
  assert.equal(apply(s,[cell()]),s);assert.equal(apply(s,[cell(2),cell()],2),s);
  assert.equal(editDraft(s,{type:"select",index:-1}),s);
  assert.equal(editDraft(s,{type:"select",index:0.1}),s);
});
