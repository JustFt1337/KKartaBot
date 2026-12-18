import {useState} from "react";
import {recipe,stockNames} from "../../generated/rules";
import {fromKartaCatalog,planCraft} from "../craftPlan";
import {blenderCatalog} from "../blenderCatalog";
import {available,equipmentCatalog} from "./equipment";
import {t} from "../ui";
type Stock=Record<string,string|null>;
type Reserve=Record<string,string>;
const recipes=blenderCatalog(fromKartaCatalog(stockNames,recipe));
const resources=[...new Set(["Treat","Royal Jelly","Honey",...[...recipes.values()].flatMap(r=>r.ingredients.map(([name])=>name))])].sort();
export function BudgetEditor({stock,reserve,onChange}:{stock:Stock,reserve:Reserve,onChange:(stock:Stock,reserve:Reserve)=>void}){
 const [item,select]=useState("Honey");
 return <section className="p2-budget"><h3>{t("Запасы и резерв","Stock and reserves")}</h3>
 <label>{t("Ресурс","Resource")}<select value={item} onChange={e=>select(e.target.value)}>{resources.map(x=><option key={x}>{x}</option>)}</select></label>
 <label>{t("В наличии","On hand")}<input aria-label={t("В наличии","On hand")} inputMode="numeric" placeholder={t("Неизвестно","Unknown")} value={stock[item]??""} onChange={e=>{const s=e.target.value;if(/^\d{0,30}$/.test(s))onChange({...stock,[item]:s?BigInt(s).toString():null},reserve)}}/></label>
 <label>{t("Не расходовать","Keep in reserve")}<input inputMode="numeric" value={reserve[item]??""} placeholder="0" onChange={e=>{const s=e.target.value;if(/^\d{0,30}$/.test(s))onChange(stock,{...reserve,[item]:s?BigInt(s).toString():"0"})}}/></label>
 <p>{t("Можно распределить","Available to allocate")}: {available(stock[item],reserve[item])?.toLocaleString()??"—"}</p></section>
}
export function EquipmentPanel({item,stock,reserve}:{item:string,stock:Stock,reserve:Reserve}){
 const e=equipmentCatalog.find(v=>v.id===item);if(!e)return null;
 const projection=planCraft(recipes,[{item,quantity:1}],new Map(),new Map());
 return <section className="p2-equipment"><h3>{t("Цена предмета","Purchase cost")}</h3><dl>{Object.entries(e.cost).map(([m,n])=>{const a=available(stock[m],reserve[m]);return <div key={m}><dt>{m}</dt><dd>{a===null?"—":a.toLocaleString()} / {BigInt(n).toLocaleString()}</dd></div>})}</dl>
 {projection.ok&&<details><summary>{t("Сырьё для крафта с нуля","Materials to craft from scratch")}</summary><p>{t("Без учёта запасов и очереди. Не прибавляется к цене предмета.","No stock or queue applied. Not added to purchase cost.")}</p>{projection.lines.filter(r=>r.external>0n).map(r=><p key={r.item}>{r.item} · {r.external.toLocaleString()}</p>)}</details>}</section>
}
