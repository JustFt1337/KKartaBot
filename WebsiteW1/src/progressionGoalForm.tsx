import { useState } from "react";
import {t} from "./ui";
import {openGoals,editGoal,type Draft,type GoalChange} from "./progressionPlan";
import type {PlanError} from "./progressionPlan";
type Props={source:string;commit:(value:string)=>void;errorText:(e:PlanError)=>string};
export function GuidedGoalEditor({source,commit,errorText}:Props){
  const [open,setOpen]=useState(false),[draft,setDraft]=useState<Draft|null>(null),[error,setError]=useState<PlanError|null>(null);
  const [sel,setSel]=useState(""),[id,setId]=useState(""),[title,setTitle]=useState(""),[after,setAfter]=useState<string[]>([]),[done,setDone]=useState(false);
  const [resource,setResource]=useState(""),[costMode,setCostMode]=useState<"set"|"unknown"|"remove">("set"),[amount,setAmount]=useState("");
  function fill(plan:Draft,k:string){
    const goal=plan.goals.find(g=>g.id===k);
    setSel(k);setId(k);setTitle(goal?.title||"");setAfter(goal?.after||[]);setDone(!!goal?.done);
    setResource("");setCostMode("set");setAmount("");setError(null);
  }
  function toggle(){if(open){setOpen(false);setError(null);return;}
    const r=openGoals(source);setOpen(true);if(!r.ok){setDraft(null);setError(r);return;}
    setDraft(r.plan);fill(r.plan,"");
  }
  function selectCost(k:string){
    setResource(k);const val=draft?.goals.find(g=>g.id===sel)?.spend?.[k];
    setCostMode(val===null?"unknown":"set");setAmount(typeof val==="string"?val:"");
  }
  function submit(e:React.FormEvent){e.preventDefault();
    const update:GoalChange={mode:sel?"edit":"add",id,title,after,done,...(resource?{cost:{resource,mode:costMode,amount}}:{})};
    const r=editGoal(source,update);if(!r.ok){setError(r);return;}commit(r.json);
  }
  const msg=t("Структурированная форма","Guided goal form");
  return <div className="kp-guided">
    <button type="button" className="bare" id="kp-form-toggle" aria-expanded={open} aria-controls="kp-guided-content" onClick={toggle}>{msg}</button>
    <div id="kp-guided-content" hidden={!open}>
      {error&&<p role="alert">{errorText(error)} <code>{error.code}</code></p>}
      {draft&&<form onSubmit={submit} onChange={()=>setError(null)}>
        <p>{t("Форма меняет только черновик. Новая цель добавляется в targets; условия minimum и остальные расходы сохраняются. Редактирование JSON закроет форму без применения.","This changes only your draft. New goals become targets; minimum conditions and other costs are preserved. Editing the JSON closes the form without applying.")}</p>
        <label htmlFor="kp-select-goal">{t("Выберите цель","Choose a goal")}</label>
        <select id="kp-select-goal" value={sel} onChange={e=>fill(draft,e.currentTarget.value)}>
          <option value="">{t("Новая цель","New goal")}</option>{draft.goals.map(g=><option key={g.id} value={g.id}>{g.title} ({g.id})</option>)}
        </select>
        <label htmlFor="kp-goal-id">{t("ID цели","Goal ID")}</label>
        <input id="kp-goal-id" required maxLength={48} pattern="[a-z][a-z0-9_\-]{0,47}" value={id} disabled={!!sel} onChange={e=>setId(e.currentTarget.value)} aria-describedby="kp-id-help"/>
        <small id="kp-id-help">{t("Строчные латинские буквы, цифры, дефис или _. Начните с буквы.","Start with a lowercase ASCII letter; then lowercase letters, digits, a hyphen or _.")}</small>
        <label htmlFor="kp-goal-title">{t("Название цели","Goal title")}</label>
        <input id="kp-goal-title" required value={title} maxLength={192} onChange={e=>setTitle(e.currentTarget.value)}/>
        {draft.goals.some(g=>g.id!==sel)&&<fieldset><legend>{t("Предшественники","Prerequisites")}</legend>
          {draft.goals.filter(g=>g.id!==sel).map(g=><label key={g.id} className="kp-check"><input type="checkbox" checked={after.includes(g.id)} onChange={e=>setAfter(e.currentTarget.checked?[...after,g.id]:after.filter(k=>k!==g.id))}/>{g.title} <code>{g.id}</code></label>)}</fieldset>}
        <label className="kp-check"><input type="checkbox" checked={done} onChange={e=>setDone(e.currentTarget.checked)}/>{t("Уже выполнена","Already completed")}</label>
        {draft.resources.length>0&&<fieldset><legend>{t("Один расход (необязательно)","One cost (optional)")}</legend>
          <label htmlFor="kp-cost-resource">{t("Ресурс","Resource")}</label>
          <select id="kp-cost-resource" value={resource} onChange={e=>selectCost(e.currentTarget.value)}>
            <option value="">{t("Не менять расходы","Keep existing costs")}</option>{draft.resources.map(r=><option key={r.id} value={r.id}>{r.label||r.id}</option>)}
          </select>
          {resource&&<><label htmlFor="kp-cost-mode">{t("Вид расхода","Cost setting")}</label>
            <select id="kp-cost-mode" value={costMode} onChange={e=>setCostMode(e.currentTarget.value as typeof costMode)}>
              <option value="set">{t("Точное количество","Exact amount")}</option><option value="unknown">{t("Количество неизвестно","Unknown amount")}</option>
              <option value="remove">{t("Убрать запись расхода","Remove cost entry")}</option>
            </select>
            {costMode==="set"&&<><label htmlFor="kp-cost-amount">{t("Количество","Amount")}</label>
              <input id="kp-cost-amount" required inputMode="numeric" pattern="0|[1-9][0-9]{0,29}" maxLength={30} value={amount} onChange={e=>setAmount(e.currentTarget.value)}/></>}</>}
        </fieldset>}
        <button type="submit">{t("Применить к черновику","Apply to draft")}</button>
      </form>}
    </div>
  </div>;
}
