import { blenderCatalog, gear } from "./blenderCatalog";
import type {User} from "./api";
import { TicketPanel } from "./ticketPanel";
import { useState } from "react";
import { demoStock, stockNames, recipe } from "../generated/rules";
import { Picture } from "./picture";
import { RecipePicker,artKey } from "./recipePicker";
import { Icon, t } from "./ui";
import { fromKartaCatalog, planCraft, type RecipeGoal } from "./craftPlan";
import "./craftPanel.css";

const catalog = blenderCatalog(fromKartaCatalog(stockNames, recipe));
const products = [...catalog.keys()];
const resources = [...new Set([...products, ...[...catalog.values()].flatMap(r => r.ingredients.map(([name]) => name))])].sort();
function Quantity({label, value, max, min=0, update}: {
  label: string; value: number; max: number; min?:number; update: (x: number) => void;
}) {
  return <label>{label}<input type="number" step={1} min={min} max={max}
    value={Number.isFinite(value)?value:""} onChange={e => update(e.currentTarget.valueAsNumber)} /></label>;
}
export function useCraftPlanner() {
  const [goals, setGoals] = useState<RecipeGoal[]>([{item:"Glue", quantity:1}]);
  const [stock, setStock] = useState(new Map<string,number>()), [queue, setQueue] = useState(new Map<string,number>());
  const [external, setExternal] = useState(new Set<string>());
  return {goals,setGoals,stock,setStock,queue,setQueue,external,setExternal};
}
export function RecipeWorkspace({user,fmt}:{user:User|null;fmt:(v:number|bigint)=>string}) {
 return <ScopedWorkspace key={user?.kkid??"guest"} profiles={user?.profiles??[]} fmt={fmt}/>;
}
function ScopedWorkspace({profiles,fmt}:{profiles:User["profiles"];fmt:(v:number|bigint)=>string}){
 const [pid,setPid]=useState(""), selected=profiles.some(p=>p.pid===pid)?pid:"";
 return <RecipeDraft key={selected} fmt={fmt} profile={<label className="cr-profile">{t("Игровой профиль","Game profile")}<select value={selected} onChange={e=>setPid(e.target.value)}><option value="">{t("Ручной план","Manual plan")}</option>{profiles.map(p=><option key={p.pid} value={p.pid}>{p.name}</option>)}</select></label>}/>;
}
function RecipeDraft({fmt,profile}:{fmt:(v:number|bigint)=>string;profile:React.ReactNode}){
 return <CraftPanel planner={useCraftPlanner()} profile={profile} fmt={fmt}/>;
}
export function CraftPanel({planner,fmt,profile}: {profile:React.ReactNode;planner:ReturnType<typeof useCraftPlanner>;fmt:(v:number|bigint)=>string}) {
  const {goals,setGoals,stock,setStock,queue,setQueue,external,setExternal} = planner;
  const result = planCraft(catalog,goals,stock,queue,external);
  const edit = (index:number,patch:Partial<RecipeGoal>) => setGoals(rows => rows.map((g,i) => i===index ? {...g,...patch} : g));
  const setQty = (item:string,n:number,pending:boolean) => (pending?setQueue:setStock)(old => new Map(old).set(item,n));
  const resourcesInPlan = result.ok ? result.lines.map(r => r.item) : resources;
  const supply = (item:string) => <fieldset className="craft-stock" key={item}><legend>{item}</legend>
    <div><Quantity label={t("В наличии","On hand")+" · "+item} value={stock.get(item)??0} max={Number.MAX_SAFE_INTEGER} update={n => setQty(item,n,false)} />
    {catalog.has(item) && !gear[item] && <Quantity label={t("Ожидается из очереди","Queued output")+" · "+item} value={queue.get(item)??0} max={Number.MAX_SAFE_INTEGER} update={n => setQty(item,n,true)} />}</div>
  </fieldset>;
  const [favorites,fav]=useState<string[]>([]), [recent,remember]=useState<string[]>([]);

  const categories:Record<string,string>={All:t("Все","All"),Materials:t("Материалы","Materials"),Tools:t("Инструменты","Tools"),Masks:t("Маски","Masks"),Belts:t("Пояса","Belts"),Bags:t("Рюкзаки","Bags"),Planters:t("Плантеры","Planters")};
  function choose(i:number,item:string){edit(i,{item}); remember(old=>[item,...old.filter(x=>x!==item)].slice(0,5));}
  function tree(item:string,depth:number): React.ReactNode {
    const spec=catalog.get(item);
    if(!spec || depth>10)return null;
    return <ul className="cr-tree">{spec.ingredients.map(([name,count])=>{
      const r=result.ok?result.lines.find(x=>x.item===name):null;
      const label=<><Picture id={artKey(name)} size={24}/><b>{name}</b><small>×{count}</small></>;
      return <li key={name}><div className="cr-node">{catalog.has(name)?<button className="cr-exclude" aria-pressed={external.has(name)} onClick={()=>setExternal(old=>{const n=new Set(old);if(n.has(name))n.delete(name);else n.add(name);return n})}>{external.has(name)?t("Включить","Include"):t("Исключить","Exclude")}</button>:null}
      <details open={depth===0 && spec.ingredients.length<=4 && !external.has(name)}><summary>{label}{r && <span className={r.missing?"cr-short":"cr-ok"}>{r.missing?"−":"✓"}{fmt(r.missing||r.required)}</span>}</summary>
      {r&&<small className="cr-breakdown">{t("Общий запас / нужно","Plan stock / required")}: {fmt(r.fromStock)} / {fmt(r.required)}{r.fromQueue>0n&&<mark>{t("Очередь","Queued")}: {fmt(r.fromQueue)}</mark>}{r.minutes>0n&&<mark>Blender · {fmt(r.minutes)} {t("мин","min")}</mark>}</small>}
      {!external.has(name)&&tree(name,depth+1)}</details></div></li>;})}</ul>;

  }
  return <>
    <div className="line spread heading"><h1>{t("Расчёт рецепта","Recipe calculator")}</h1></div>
    <div className="cr-hero"><span className="cr-hero-icon"><Picture id={artKey(goals[0]?.item??"")} size={45}/></span><div><small>{t("ВАШ ПЛАН","YOUR PLAN")}</small><h2>{goals[0]?.item??"—"} <em>×{(Number.isFinite(goals[0]?.quantity)?goals[0].quantity:"—")}</em></h2>{goals.length>1&&<small>+{goals.length-1} {t("другие цели","other goals")}</small>}</div>{result.ok&&<div className="cr-facts"><div><b>{fmt(result.minutes/60n)}:{String(result.minutes%60n).padStart(2,"0")}</b><small>{t("Blender · ч:мин","Blender · h:min")}</small></div><div><b>{result.lines.filter(x=>x.external>0n).length}</b><small>{t("Видов не хватает","Materials missing")}</small></div></div>}{goals[0]&&<div className="cr-stepper" role="group" aria-label={t("Количество первой цели","First target quantity")}><button aria-label={t("Уменьшить","Decrease")} disabled={!(goals[0].quantity>1)} onClick={()=>edit(0,{quantity:goals[0].quantity-1})}>−</button><output>{Number.isFinite(goals[0].quantity)?fmt(goals[0].quantity):"—"}</output><button aria-label={t("Увеличить","Increase")} disabled={!(goals[0].quantity<1000000)} onClick={()=>edit(0,{quantity:goals[0].quantity+1})}>+</button></div>}</div>
    <div className="split cr-work">
      <section><h2>{t("Цели крафта","Crafting goals")}</h2>
        {profile}<small>{t("Запасы вводятся вручную. Смена профиля начинает новый план.","Manual stock. Changing profile starts a fresh plan.")}</small>
        {goals.map((g,i) => <fieldset className="craft-goal" key={i}><legend>{t("Цель","Goal")} {i+1}</legend>
          <RecipePicker item={g.item} options={products} groups={categories} choose={item=>choose(i,item)}/>
          <button className="cr-star" aria-pressed={favorites.includes(g.item)} onClick={()=>fav(old=>old.includes(g.item)?old.filter(x=>x!==g.item):[...old,g.item])}>{favorites.includes(g.item)?"★":"☆"} {t("Избранное","Favorite")}</button>
          <Quantity label={t("Нужно всего","Target quantity")+" "+(i+1)} value={g.quantity} min={1} max={1000000} update={quantity => edit(i,{quantity})} />
          <button className="bare" onClick={()=>setGoals(rows=>rows.filter((_,k)=>k!==i))} aria-label={t("Удалить цель ","Remove goal ")+(i+1)}><Icon id="close" /></button>
        </fieldset>)}
        <button disabled={goals.length>=20} onClick={()=>setGoals(rows=>[...rows,{item:products.find(k=>!rows.some(g=>g.item===k))||products[0],quantity:1}])}>
          <Icon id="plus"/>{t("Добавить цель","Add goal")}</button>
        {goals.length>0 && [favorites,recent].map((list,i)=>list.length>0&&<div className="cr-chips" key={i}><small>{i?t("Недавние","Recent"):t("Избранное","Favorites")}</small>{list.map(k=><button key={k} onClick={()=>choose(0,k)}>{k}</button>)}</div>)}
        <details className="craft-supplies"><summary>{t("Запасы и очередь Blender","Inventory and Blender queue")}</summary>
          <p>{t("Введите свободный остаток после расхода на текущую очередь. В очереди укажите будущие готовые предметы, не партии и не минуты.","Use free stock after ingredients reserved for queued work. Queue inputs are future output items, not batches or minutes.")}</p>
          <div className="line wrap"><button onClick={()=>{setStock(new Map());setQueue(new Map());}}>{t("Очистить запасы","Clear supplies")}</button>
            <button onClick={()=>{setStock(new Map(resources.map(k=>[k,demoStock[stockNames.indexOf(k)]||0])));setQueue(new Map());}}>{t("Демоинвентарь","Demo stock")}</button></div>
          {resourcesInPlan.map(supply)}
        </details>
      </section>
      <section aria-live="polite"><h2>{t("План материалов","Materials plan")}</h2>
        {!result.ok ? <p>{result.reason==="goal"?t("Нужны целые цели от 1 до 1 000 000, не более 20 строк.","Enter 1–1,000,000 items per goal, up to 20 rows.")
          :result.reason==="inventory" || result.reason==="queue"?t("Исправьте запас или очередь: нужны целые неотрицательные значения.","Use nonnegative whole numbers for inventory and queued output.")
          :t("Рецепты не прошли проверку. Расчёт недоступен.","Recipe data failed validation. No estimate available.")}</p>:<>
          <p>{t("Новая работа Blender","New Blender work")}</p><strong>{fmt(result.minutes/60n)} {t("ч","h")} {fmt(result.minutes%60n)} {t("мин","min")}</strong>
          <p>{t("Базовое время работы, без уже запущенной очереди и ускорений. Это не время готовности по часам.","Base work only, excluding existing jobs and speedups. Not a wall-clock completion forecast.")}</p>
          <div className="cr-blueprint"><h3>{t("Состав рецепта","Recipe tree")}</h3><small>{t("× на партию · дефицит по общему плану","× per batch · shortfall across the plan")}</small>{[...new Set(goals.map(g=>g.item))].map(item=><details open key={item}><summary><Picture id={artKey(item)} size={32}/><b>{item}</b></summary>{external.has(item)?<small>{t("Без крафта","Obtain without crafting")}</small>:tree(item,0)}</details>)}</div>
          <details className="cr-ledger"><summary>{t("Общий расчёт и исключения","Shared allocation and exclusions")}</summary>{result.lines.map(row=><div className="ingredient craft-line" key={row.item} data-resource={row.item}>
            <div className="line"><Picture id={artKey(row.item)} size={28}/><b>{row.item}</b></div>
            <dl><div><dt>{t("Требуется","Required")}</dt><dd>{fmt(row.required)}</dd></div>
              {row.fromStock>0n && <div><dt>{t("Из запаса","From stock")}</dt><dd>{fmt(row.fromStock)}</dd></div>}
              {row.fromQueue>0n && <div><dt>{t("Из очереди","From queue")}</dt><dd>{fmt(row.fromQueue)}</dd></div>}
              {row.batches>0n && <div><dt>{t("Новые партии","New batches")}</dt><dd>{fmt(row.batches)}</dd></div>}
              {row.surplus>0n && <div><dt>{t("Сверх цели","Surplus")}</dt><dd>{fmt(row.surplus)}</dd></div>}
              {row.external>0n && <div><dt>{t("Ещё добыть","Still to obtain")}</dt><dd className="loss">{fmt(row.external)}</dd></div>}
            </dl>
            {catalog.has(row.item) && <button className="bare" aria-pressed={external.has(row.item)} onClick={()=>setExternal(old=>{
              const next=new Set(old); if(next.has(row.item)) next.delete(row.item); else next.add(row.item); return next;
            })}>{external.has(row.item)?t("Включить крафт","Plan crafting"):t("Добыть без крафта","Obtain without crafting")}</button>}
          </div>)}</details>
          <h3>{t("Базовые материалы · всего","Base materials · plan totals")}</h3>
          <div className="cr-base">{result.lines.filter(x=>!catalog.has(x.item)||external.has(x.item)).map(x=><div key={x.item}><Picture id={artKey(x.item)} size={28}/><b>{x.item}</b><span className={x.external?"loss":"gain"}>{x.external?t("Не хватает ","Short ")+fmt(x.external):t("В наличии","Covered")}</span><small>{fmt(x.fromStock+x.fromQueue)} / {fmt(x.required)}</small></div>)}</div>
        </>}
      </section>
    </div>
    <TicketPanel fmt={fmt} />
  </>;
}
