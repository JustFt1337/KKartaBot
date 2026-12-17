import { bees, bond, compatibleGear, mutations } from "../generated/rules.js";
import type { HiveCell } from "./hiveDraft";
export const hiveFileLimit=32768, manualHiveVersion="karta.manual-hive/1";
type Reason="size"|"json"|"schema"|"catalog"|"slots"|"cell"|"mutation"|"gear"|"form";
export type DecodeHive={ok:true;cells:HiveCell[]}|{ok:false;reason:Reason;slot?:number};
const fields=["type","level","gift","mutation","value","equip"] as const;
function record(x:unknown):x is Record<string,unknown>{return !!x&&typeof x==="object"&&!Array.isArray(x);}
function only(x:Record<string,unknown>,keys:readonly string[]){
  return Object.keys(x).length===keys.length&&keys.every(k=>Object.hasOwn(x,k));
}
function select(c:HiveCell):HiveCell{
  return {type:c.type,level:c.level,gift:c.gift,mutation:c.mutation,value:c.value,equip:c.equip};
}
function validate(raw:unknown):DecodeHive{
  if(!record(raw)||!only(raw,["schema","species","cells"])||raw.schema!==manualHiveVersion)return {ok:false,reason:"schema"};
  // Numeric type IDs are *positions in this catalog*, not Roblox/game IDs. No partial remapping.
  if(!Array.isArray(raw.species)||raw.species.length!==bees.length||!bees.every((v,i)=>v===(raw.species as unknown[])[i]))return {ok:false,reason:"catalog"};
  if(!Array.isArray(raw.cells)||raw.cells.length!==50)return {ok:false,reason:"slots"};
  const cells:HiveCell[]=[];
  for(const [slot,c] of raw.cells.entries()){
    if(!record(c)||!only(c,fields)||typeof c.type!=="number"||!Number.isInteger(c.type)||c.type<0||c.type>=bees.length||
      typeof c.level!=="number"||!Number.isInteger(c.level)||c.level<1||c.level>Math.min(22,bond.length)||
      typeof c.gift!=="boolean"||typeof c.mutation!=="string"||c.mutation.length>40||
      typeof c.value!=="number"||!Number.isSafeInteger(c.value)||typeof c.equip!=="string"||c.equip.length>100)
      return {ok:false,reason:"cell",slot};
    // A recorded roll may predate the current level. Follow W0's stored mutation interval,
    // not the narrower current-level list offered when rolling a new value.
    const rule=mutations.find(m=>m.key===c.mutation);
    if(c.mutation===""?c.value!==0:!rule||c.value<rule.min||c.value>rule.max)
      return {ok:false,reason:"mutation",slot};
    cells.push({type:c.type,level:c.level,gift:c.gift,mutation:c.mutation,value:c.value,equip:c.equip});
  }
  for(const [slot,c] of cells.entries()) if(c.equip&&!compatibleGear(c,cells).some(g=>g.name===c.equip))
    return {ok:false,reason:"gear",slot};
  return {ok:true,cells};
}
export function encodeManualHive(cells:readonly HiveCell[]):string|null{
  const envelope={schema:manualHiveVersion,species:[...bees],cells:cells.map(select)};
  if(!validate(envelope).ok)return null;
  const text=JSON.stringify(envelope,null,2)+"\n";
  return new TextEncoder().encode(text).length<=hiveFileLimit?text:null;
}
export function decodeManualHive(input:string):DecodeHive{
  if(input.length>hiveFileLimit || new TextEncoder().encode(input).length>hiveFileLimit)return {ok:false,reason:"size"};
  const text=input.replace(/^\uFEFF/,"");let value:unknown;
  try{value=JSON.parse(text);}catch{return {ok:false,reason:"json"};}
  const result=validate(value);if(!result.ok)return result;
  // Canonical key/primitive spelling; insignificant JSON whitespace may vary. Reject duplicate
  // keys rather than silently accepting the last value (JSON.parse itself would discard earlier ones).
  const compact=text.replace(/"(?:\\.|[^"\\])*"|[\t\n\r ]+/g,s=>s[0]==='"'?s:"");
  if(compact!==JSON.stringify(value))return {ok:false,reason:"form"};
  return result;
}
