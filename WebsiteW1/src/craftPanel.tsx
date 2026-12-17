import { TicketPanel } from "./ticketPanel";
import { useState } from "react";
import { demoStock, stockNames, recipe } from "../generated/rules";
import { Picture } from "./picture";
import { Picker, Icon, t } from "./ui";
import { fromKartaCatalog, planCraft, type RecipeGoal } from "./craftPlan";
import "./craftPanel.css";

const catalog = fromKartaCatalog(stockNames, recipe);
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
export function CraftPanel({planner,fmt}: {planner:ReturnType<typeof useCraftPlanner>;fmt:(v:number|bigint)=>string}) {
  const {goals,setGoals,stock,setStock,queue,setQueue,external,setExternal} = planner;
  const result = planCraft(catalog,goals,stock,queue,external);
  const edit = (index:number,patch:Partial<RecipeGoal>) => setGoals(rows => rows.map((g,i) => i===index ? {...g,...patch} : g));
  const setQty = (item:string,n:number,pending:boolean) => (pending?setQueue:setStock)(old => new Map(old).set(item,n));
  const resourcesInPlan = result.ok ? result.lines.map(r => r.item) : resources;
  const supply = (item:string) => <fieldset className="craft-stock" key={item}><legend>{item}</legend>
    <div><Quantity label={t("В наличии","On hand")+" · "+item} value={stock.get(item)??0} max={Number.MAX_SAFE_INTEGER} update={n => setQty(item,n,false)} />
    {catalog.has(item) && <Quantity label={t("Ожидается из очереди","Queued output")+" · "+item} value={queue.get(item)??0} max={Number.MAX_SAFE_INTEGER} update={n => setQty(item,n,true)} />}</div>
  </fieldset>;
  return <>
    <div className="line spread heading"><h1>{t("Расчёт рецепта","Recipe calculator")}</h1></div>
    <div className="split">
      <section><h2>{t("Цели крафта","Crafting goals")}</h2>
        <p>{t("План вручную: запасы общие для всех целей. Игровой инвентарь не читается.","Plan manually. All goals share one inventory; nothing is read from the game.")}</p>
        {goals.map((g,i) => <fieldset className="craft-goal" key={i}><legend>{t("Цель","Goal")} {i+1}</legend>
          <Picker title={t("Предмет","Item")+" "+(i+1)} value={g.item} options={products} change={item => edit(i,{item})}
            info={products.map(k=>({icon:<Picture id={"item:"+k} size={28} />}))} />
          <Quantity label={t("Нужно всего","Target quantity")+" "+(i+1)} value={g.quantity} min={1} max={1000000} update={quantity => edit(i,{quantity})} />
          <button className="bare" onClick={()=>setGoals(rows=>rows.filter((_,k)=>k!==i))} aria-label={t("Удалить цель ","Remove goal ")+(i+1)}><Icon id="close" /></button>
        </fieldset>)}
        <button disabled={goals.length>=20} onClick={()=>setGoals(rows=>[...rows,{item:products.find(k=>!rows.some(g=>g.item===k))||products[0],quantity:1}])}>
          <Icon id="plus"/>{t("Добавить цель","Add goal")}</button>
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
          {result.lines.map(row=><div className="ingredient craft-line" key={row.item} data-resource={row.item}>
            <div className="line"><Picture id={"item:"+row.item} size={28}/><b>{row.item}</b></div>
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
          </div>)}
        </>}
      </section>
    </div>
    <TicketPanel fmt={fmt} />
  </>;
}
