/** Bounded, tab-local history for the existing manual editor. */
export type HiveCell = {
  type: number; level: number; gift: boolean; mutation: string; value: number; equip: string;
};
type DraftFrame = {cells: HiveCell[]; selected:number};
type Step = {before:DraftFrame;after:DraftFrame};
export type DraftState = {current:DraftFrame;past:Step[];future:Step[]};
export type DraftEvent = {type:"select";index:number} | {type:"apply";cells:HiveCell[];index?:number}
  | {type:"undo"} | {type:"redo"};
export const historyLimit=40;
const keys = ["type","level","gift","mutation","value","equip"] as const;
export const sameCell = (a:HiveCell,b:HiveCell) => keys.every(k=>a[k]===b[k]);
export function sameHive(a:readonly HiveCell[],b:readonly HiveCell[]) {
  return a.length===b.length && a.every((cell,i)=>sameCell(cell,b[i]));
}
const copyCells=(v:readonly HiveCell[])=>v.map(cell=>({...cell}));
export function startDraft(cells:HiveCell[]):DraftState {
  return {current:{cells:copyCells(cells),selected:0},past:[],future:[]};
}
export function editDraft(state:DraftState, event:DraftEvent):DraftState {
  switch(event.type){
    case "select": {
      if(!Number.isInteger(event.index) || event.index<0 || event.index>=state.current.cells.length || event.index===state.current.selected) return state;
      return {...state,current:{...state.current,selected:event.index}};
    }
    case "apply": {
      // Only local, fixed-shape complete drafts; a partial observation is not a replacement.
      if(event.cells.length!==state.current.cells.length) return state;
      const selected=event.index??state.current.selected;
      if(!Number.isInteger(selected) || selected<0 || selected>=event.cells.length) return state;
      if(sameHive(state.current.cells,event.cells)) return editDraft(state,{type:"select",index:selected});
      const after={cells:copyCells(event.cells),selected};
      return {current:after,past:[...state.past,{before:state.current,after}].slice(-historyLimit),future:[]};
    }
    case "undo": {
      const step=state.past.at(-1); if(!step) return state;
      return {current:step.before,past:state.past.slice(0,-1),future:[...state.future,step]};
    }
    case "redo": {
      const step=state.future.at(-1); if(!step) return state;
      return {current:step.after,past:[...state.past,step],future:state.future.slice(0,-1)};
    }
  }
}
