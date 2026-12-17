import type { HiveCell } from "./hiveDraft";
export type SlotField = "bee"|"level"|"gifted"|"mutation"|"beequip";
export type DraftDiff = {
  ok:true; slots:{index:number; fields:SlotField[]}[]; byField:Record<SlotField,number>;
  species:{type:number;from:number;to:number}[]; giftedBefore:number; giftedAfter:number;
  training:{from:number;to:number;bees:number;progress:number}[];
} | {ok:false};

/** Slot numbers and species indices are relative to the same fixed local W0 catalog. Never pass v2/native rows. */
export function compareManualDrafts(a:readonly HiveCell[], b:readonly HiveCell[], typeCount:number):DraftDiff {
  const valid=(c:HiveCell) => !!c && Number.isInteger(c.type) && c.type>=0 && c.type<typeCount &&
    Number.isInteger(c.level) && c.level>=1 && c.level<=22 && typeof c.gift==="boolean" &&
    typeof c.mutation==="string" && Number.isSafeInteger(c.value) && c.value>=0 && typeof c.equip==="string";
  if(!Number.isInteger(typeCount)||typeCount<1||a.length!==50||b.length!==50 ||
    !Array.from(a).every(valid) || !Array.from(b).every(valid)) return {ok:false};
  const byField:Record<SlotField,number>={bee:0,level:0,gifted:0,mutation:0,beequip:0};
  const slots:{index:number;fields:SlotField[]}[]=[], counts=new Map<number,[number,number]>();
  const levels=new Map<string,{from:number;to:number;bees:number;progress:number}>();
  let giftedBefore=0,giftedAfter=0;
  for(let i=0;i<50;i++){
    const x=a[i],y=b[i],fields:SlotField[]=[];
    for (const [k,part] of [[x.type,0],[y.type,1]] as const) {
      const pair=counts.get(k)??[0,0];pair[part]++;counts.set(k,pair);
    }
    giftedBefore+=Number(x.gift);giftedAfter+=Number(y.gift);
    if(x.type!==y.type)fields.push("bee");if(x.level!==y.level)fields.push("level");
    if(x.gift!==y.gift)fields.push("gifted");
    if(x.mutation!==y.mutation||x.value!==y.value)fields.push("mutation");
    if(x.equip!==y.equip)fields.push("beequip");
    if(fields.length){slots.push({index:i,fields});for(const k of fields)byField[k]++;}
    // Replacing a bee is not a known training cost. Never subtract levels from a bill or assume bond already earned.
    if(x.type===y.type && y.level>x.level) {
      const key=x.level+":"+y.level, g=levels.get(key)??{from:x.level,to:y.level,bees:0,progress:0};
      g.bees++;levels.set(key,g);
    }
  }
  const species=[...counts].filter(([,n])=>n[0]!==n[1]).sort(([x],[y])=>x-y)
    .map(([type,[from,to]])=>({type,from,to}));
  return {ok:true,slots,byField,species,giftedBefore,giftedAfter,training:[...levels.values()]};
}
