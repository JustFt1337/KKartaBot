import { useEffect, useRef, useState, type ReactNode } from "react";
import { api, type User } from "./api";
import { amount } from "./live-format";
import { safeEpoch } from "./owner-page";
import { t } from "./ui";

type Pref = { rev:number; stats:boolean };
type Live = { pid:string; sid:string; at:number; honey:string|null; fresh?:boolean;
  session?: { sid:string; net:string|null; honey_hour:string|null } };
type Result = { kind:"off" | "empty" } | {kind:"ready"; value:Live};
type Status = "idle" | "loading" | "ok" | "changed" | "denied" | "error";
const none = new Map<string,Result>();
const validPref = (p:Pref)=>p && Number.isSafeInteger(p.rev) && p.rev>=0 && typeof p.stats==="boolean";
const safeDecimal = (x:unknown)=>x===null || (typeof x==="string" && x.length<=100 && /^-?\d+(?:\.\d+)?(?:E[+-]?\d{1,2})?$/i.test(x));

export function ManualSummary({u,children}:{u:User;children:(data:ReadonlyMap<string,Result>)=>ReactNode}) {
  const [open,toggle]=useState(false),[selected,select]=useState<string[]>([]),[status,mark]=useState<Status>("idle");
  const [data,show]=useState<ReadonlyMap<string,Result>>(none);
  const pending=useRef<AbortController|null>(null);
  const profiles=u.profiles.filter(p=>p.active);
  function clear() { pending.current?.abort(); pending.current=null; show(none); mark("idle"); }
  useEffect(()=>{
    const hidden=()=>{if(document.visibilityState!=="visible")clear();};
    document.addEventListener("visibilitychange",hidden);
    window.addEventListener("pagehide",clear);
    return ()=>{pending.current?.abort();pending.current=null;document.removeEventListener("visibilitychange",hidden);window.removeEventListener("pagehide",clear);};
  },[]);
  function pick(pid:string) {
    clear();
    select(current=>current.includes(pid)?current.filter(x=>x!==pid):
      (current.length<3 && profiles.some(p=>p.pid===pid)?[...current,pid]:current));
  }
  async function load() {
    if(pending.current || !u.telemetry_lab || document.visibilityState!=="visible" ||
       !selected.length || selected.length>3 || selected.some(pid=>!profiles.some(p=>p.pid===pid)))return;
    const r=new AbortController();
    pending.current=r;show(none);mark("loading");
    const valid=()=>pending.current===r && !r.signal.aborted && document.visibilityState==="visible";
    const next=new Map<string,Result>(), revisions=new Map<string,Pref>();
    const prefs=(pid:string)=>api<Pref>("w2/preferences",{pid},r.signal);
    try {
      // Intentional sequential reads. Never launch a sweep over all account slots.
      for(const pid of selected) {
        const p=await prefs(pid);
        if(!valid())return;
        if(!validPref(p))throw Error("invalid_permissions");
        revisions.set(pid,p);
        if(!p.stats){next.set(pid,{kind:"off"});continue;}
        const response=await api<{rev:number;rows:Live[];next_cursor:number|null}>("w2/latest",{pid,limit:1},r.signal);
        if(!valid())return;
        if(response.rev!==p.rev){mark("changed");return;}
        if(!Array.isArray(response.rows)||response.rows.length>1||response.next_cursor!==null)throw Error("invalid_latest");
        const item=response.rows[0];
        if(!response.rows.length){next.set(pid,{kind:"empty"});continue;}
        if(!item || typeof item!=="object")throw Error("invalid_latest");
        if(item.pid!==pid || typeof item.sid!=="string" || !/^[a-f0-9]{32}$/.test(item.sid) || !safeEpoch(item.at) ||
          !(item.honey===null || (typeof item.honey==="string" && /^(?:0|[1-9]\d{0,29})$/.test(item.honey))) ||
          !(item.fresh===undefined || typeof item.fresh==="boolean") ||
          (item.session!==undefined && (!item.session || item.session.sid!==item.sid ||
            !safeDecimal(item.session.net) || !safeDecimal(item.session.honey_hour))))throw Error("invalid_scope");
        next.set(pid,{kind:"ready",value:item});
      }
      // A later profile's read could outlive an earlier profile's permissions.
      // Recheck each revision before publishing the group; there is no cross-profile DB transaction.
      for(const [pid,p] of revisions) {
        const current=await prefs(pid);
        if(!valid())return;
        if(!validPref(current) || p.rev!==current.rev || p.stats!==current.stats){mark("changed");return;}
      }
      if(valid()){show(next);mark("ok");}
    } catch(e) {
      if(valid()){show(none);mark([401,403,404].includes((e as {status?:number}).status??0)?"denied":"error");}
    } finally {if(pending.current===r)pending.current=null;}
  }
  if(!u.telemetry_lab || !profiles.length)return <>{children(none)}</>;
  const messages:Record<Status,string>={
    idle:"",
    loading:t("Читаем выбранные профили по очереди…","Reading the selected profiles one at a time…"),
    ok:t("Сводка показана в выбранных карточках. Это разовое чтение, а не онлайн-статус.","The selected cards show a one-time read, not online status."),
    changed:t("Разрешения изменились. Чтобы не смешивать данные, вся сводка очищена.","Permissions changed. The entire summary was cleared."),
    denied:t("Нет доступа к одному из профилей. Вся сводка очищена.","At least one profile is unavailable. The entire summary was cleared."),
    error:t("Не удалось прочитать все выбранные профили. Вся сводка очищена.","Not all selected profiles could be read. The entire summary was cleared."),
  };
  return <>
    <section className="live-overview manual-summary" data-live="manual-summary" aria-labelledby="profile-summary-title">
      <div className="line spread"><h2 id="profile-summary-title">{t("Сводка по профилям","Profile summary")}</h2>
        <button type="button" className="bare" aria-expanded={open} onClick={()=>{clear();select([]);toggle(!open);}}>
          {open?t("Закрыть сводку","Close summary"):t("Выбрать профили","Choose profiles")}</button></div>
      {open && <>
        <p>{t("Выберите до трёх назначенных профилей и нажмите «Обновить карточки». Фонового опроса нет.",
          "Choose up to three assigned profiles, then refresh their cards. No background polling.")}</p>
        <fieldset><legend>{t("Выбрано","Selected")}: {selected.length}/3</legend>
          {profiles.map(p=><label key={p.pid}><input type="checkbox" name="summary-profile" value={p.pid}
            checked={selected.includes(p.pid)} disabled={!selected.includes(p.pid)&&selected.length===3} onChange={()=>pick(p.pid)}/>{p.name}</label>)}
        </fieldset>
        <button type="button" disabled={!selected.length || status==="loading"} onClick={()=>void load()}>{t("Обновить карточки","Refresh selected cards")}</button>
        {messages[status] && <p role="status">{messages[status]}</p>}
      </>}
    </section>
    {children(data)}
  </>;
}

export function ProfileCardReadout({id,result,u}:{id:string;result:Result;u:User}) {
  if(result.kind!=="ready")return <div id={id} className="summary-readout" data-summary-state={result.kind}>
    <p>{result.kind==="off"?t("Статистика выключена","Statistics off"):t("Наблюдений нет","No observations")}</p></div>;
  const r=result.value, locale=(u.appearance?.numbers && u.appearance.numbers!=="auto")?u.appearance.numbers:u.lang;
  return <div id={id} className="summary-readout" data-summary-state="ready">
    <dl>{[
      [t("Баланс мёда","Honey balance"),r.honey],
      [t("Изменение мёда/ч","Balance change/h"),r.session?.honey_hour],
      [t("Изменение баланса","Session balance change"),r.session?.net],
    ].map(([label,value])=><div key={label}><dt>{label}</dt><dd>{amount(value,locale)}</dd></div>)}</dl>
    <p>{r.fresh===true?t("Свежее на момент чтения","Fresh when read"):r.fresh===false?t("Устарело на момент чтения","Stale when read"):t("Свежесть неизвестна","Freshness unknown")}
      <br/><time dateTime={new Date(r.at*1000).toISOString()}>{new Date(r.at*1000).toLocaleString(u.lang,{timeZone:u.tz,timeZoneName:"short"})}</time></p>
  </div>;
}
