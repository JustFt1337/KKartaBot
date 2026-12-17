/** Names and counting conventions are reviewed public facts about the named community model.
 * Model outputs are not game observations, spawn rates, stack counts or uptime.
 */
export const ruleRevision = "d1b3c259c7de167bad56201cd920e35689f9513e";
export const ruleBase = "https://github.com/BSSoptimizer/bssoptimizer.github.io/blob/"+ruleRevision+"/blue-hive-optimizer/index.html";
type Weight = "each" | "presence";
type Rule = {key:string; name:string; lines:string; species:readonly {bee:string;weight:Weight}[]};
export const rules:readonly Rule[] = [
  {key:"focus",name:"Focus",lines:"L1430-L1433",species:[{bee:"Music",weight:"each"},{bee:"Looker",weight:"presence"},{bee:"Commander",weight:"presence"}]},
  {key:"melody",name:"Melody",lines:"L1442-L1444",species:[{bee:"Music",weight:"each"}]},
  {key:"haste",name:"Haste",lines:"L1454-L1457",species:[{bee:"Hasty",weight:"presence"},{bee:"Shocked",weight:"presence"},{bee:"Ninja",weight:"presence"}]},
  {key:"token-link",name:"Token Link",lines:"L1467-L1470",species:[{bee:"Music",weight:"each"},{bee:"Exhausted",weight:"presence"},{bee:"Shocked",weight:"presence"}]},
];
export function auditBlueDraft(cells:readonly {type:number}[], names:readonly string[]){
  if(cells.length!==50 || new Set(names).size!==names.length ||
    rules.some(r=>r.species.some(entry=>!names.includes(entry.bee)))) return null;
  const counts=new Map<string,number>();
  for(const c of cells){
    if(!c || !Number.isInteger(c.type)||c.type<0||c.type>=names.length) return null;
    const bee=names[c.type];counts.set(bee,(counts.get(bee)||0)+1);
  }
  return rules.map(rule=>{
    const contributors=rule.species.map(entry=>{
      const bees=counts.get(entry.bee)||0;
      return {...entry,bees,units:entry.weight==="each"?bees:Number(bees>0)};
    });
    return {rule,contributors,bees:contributors.reduce((n,x)=>n+x.bees,0),units:contributors.reduce((n,x)=>n+x.units,0)};
  });
}
