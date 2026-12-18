import {planBond} from "./bondPlan";
import {bond} from "../generated/rules";
import {MiniComb} from "./hiveAtlas";
import {useState} from "react";
import "./hiveCompare.css";
import { bees, coordinates, mutations } from "../generated/rules";
import { t } from "./ui";
import { compareManualDrafts, type SlotField } from "./hiveCompare";
import type { HiveCell } from "./hiveDraft";
import type { BondGroup } from "./bondPlan";

function fieldName(f:SlotField){
  return {bee:t("Пчела","Bee"),level:t("Уровень","Level"),gifted:"Gifted",mutation:t("Мутация","Mutation"),beequip:"Beequip"}[f];
}
function value(c:HiveCell,f:SlotField):string{
  switch(f){
    case "bee":return bees[c.type]+" Bee";
    case "level":return String(c.level);
    case "gifted":return c.gift?t("Да","Yes"):t("Нет","No");
    case "mutation":{
      if(!c.mutation)return t("Нет","None");
      const r=mutations.find(m=>m.key===c.mutation);
      return (r?.name??c.mutation)+" +"+c.value+(r?.unit??"");
    }
    case "beequip":return c.equip||t("Нет","None");
  }
}

export function HiveCompare({cells,baseline,save,inspect,train}:{
  cells:HiveCell[];baseline:HiveCell[]|null;save:(base:HiveCell[]|null)=>void;
  inspect:(index:number)=>void;train:(groups:BondGroup[])=>void;
}) {
  const [side,setSide]=useState(0);
  const diff=baseline && compareManualDrafts(baseline,cells,bees.length);
  const cost=diff?.ok && diff.training.length ? planBond(bond,diff.training,"0",0) : null;
  return <section className="draft-compare" aria-label={t("Сравнение черновиков","Draft comparison")}>
    <small>HIVE LAB / 02</small><h2>{t("Текущий улей → Желаемый улей", "Current hive → Target hive")}</h2>
    <p>{t("Сохраните точку сравнения и отредактируйте улей. Это копия ручного черновика в памяти вкладки, а не снимок игрового профиля.", "Set a baseline and edit the hive. This is a tab-local copy of the manual draft, not a game-profile snapshot.")}</p>
    {!baseline && <div className="line wrap">
      <button onClick={()=>save(cells.map(c=>({...c})))}>{baseline?t("Заменить базу текущим ульем","Replace baseline with current hive"):t("Запомнить исходный улей","Set current hive as baseline")}</button>
    </div>}
    {!diff? null:!diff.ok?<p>{t("Для сравнения нужны два полных черновика одного каталога.", "Comparison requires two complete drafts from the same catalog.")}</p>:<>
      <p role="status">{t("Изменено ячеек: ","Changed slots: ")}{diff.slots.length} / 50</p>
      <p>{t("Лиловая ячейка — изменение. Три буквы — вид, число — уровень, ★ — Gifted.","Purple marks a change. Initial letters identify the bee, numbers are levels, ★ means Gifted.")}</p>
      <div className="atlas-switch">{[t("Текущий","Current"),t("Желаемый","Target")].map((s,i)=><button key={s} aria-pressed={side===i} onClick={()=>setSide(i)}>{s}</button>)}</div><div className="atlas-boards">{[baseline!,cells].map((h,i)=><figure key={i} className={side===i?"active":""}><figcaption>{i?t("Желаемый улей","Target hive"):t("Текущий улей","Current hive")}</figcaption><MiniComb cells={h} changed={diff.slots.map(s=>s.index)}/></figure>)}</div>

      {cost && cost.ok && <p><b>{cost.bond.toLocaleString()} Bond</b> · {t("на повышение уровней при нулевом начальном прогрессе","for level gains, assuming zero starting progress")}</p>}
      {diff.slots.length>0&&<>
        <p>{t("Gifted до и после: ","Gifted before and after: ")}{diff.giftedBefore} → {diff.giftedAfter}</p>
        <div className="line wrap">{(Object.keys(diff.byField) as SlotField[]).filter(k=>diff.byField[k]).map(k=><span key={k}>{fieldName(k)}: {diff.byField[k]}</span>)}</div>
        {!!diff.species.length&&<details><summary>{t("Изменение состава","Composition changes")}</summary><ul>
          {diff.species.map(s=><li key={s.type}>{bees[s.type]} Bee: {s.from} → {s.to}</li>)}
        </ul></details>}
        <details><summary>{t("По ячейкам","Slot details")}</summary>
          {diff.slots.map(({index,fields})=><div key={index} className="ingredient">
            <b>{coordinates(cells[index],index).key}</b>
            <ul>{fields.map(f=><li key={f}>{fieldName(f)}: {value(baseline![index],f)} → {value(cells[index],f)}</li>)}</ul>
            <button onClick={()=>inspect(index)}>{t("Открыть ячейку","Inspect slot")} {coordinates(cells[index],index).key}</button>
          </div>)}
        </details>
        {diff.training.length>0 && <>
          <button onClick={()=>train(diff.training)}>{t("Заменить группы в Bond","Replace Bond planner groups")}</button>
          <p>{t("Только повышение уровня того же вида в той же ячейке. Начальный прогресс 0; бонус и запас в калькуляторе не меняются.", "Only level increases for the same species in the same slot. Starting progress is 0; calculator bonus and inventory are unchanged.")}</p>
        </>}
      </>}
      <details className="compare-manage"><summary>{t("Управление сравнением","Manage comparison")}</summary><button onClick={()=>save(cells.map(c=>({...c})))}>{t("Заменить базу текущим ульем","Replace baseline with current hive")}</button><button onClick={()=>save(null)}>{t("Очистить сравнение","Clear comparison")}</button></details>
    </>}
  </section>;
}
