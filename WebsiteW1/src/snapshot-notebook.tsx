import { useCallback, useState } from "react";
import type { User } from "./api";
import { readGrantedPage, safeEpoch, usePage } from "./owner-page";
import { validSnapshotItems } from "./snapshot-values";
import { t } from "./ui";

type Kind = "inventory" | "collections";
type Snapshot = { pid:string; sid:string; at:number; expires:number; kind:Kind; items: Record<string,string | number> };
const title = (k:Kind) => k === "inventory" ? t("Инвентарь","Inventory") : t("Коллекции","Collections");
function age(at:number) {
  const lag=Math.floor(Date.now()/1000)-at;
  if (lag<0) return t("неизвестен (проверьте часы устройства)", "unknown (check device clock)");
  if (lag<60) return lag+t(" с"," s");
  if (lag<3600) return Math.floor(lag/60)+t(" мин"," min");
  if (lag<86400) return Math.floor(lag/3600)+t(" ч"," h");
  return Math.floor(lag/86400)+t(" дн."," d");
}

export function SnapshotNotebook({u,pid}:{u:User;pid:string}) {
  const [open,toggle]=useState(false),[revision,reload]=useState(0);
  return <section className="live-overview snapshot-notebook" data-live="snapshots" aria-labelledby="snapshots-title">
    <div className="line spread"><h2 id="snapshots-title">{t("Снимки инвентаря и коллекций","Inventory and collection snapshots")}</h2>
      <span className="live-label">{t("Стенд W2","W2 lab")}</span></div>
    <p>{t("Только последний принятый снимок каждого типа. Это не журнал изменений. Нативный игровой сбор этих категорий не подтверждён.",
      "Only the last accepted snapshot of each type, not a change log. Native in-game collection for these categories is not verified.")}</p>
    <div className="line wrap"><button className="bare" type="button" aria-expanded={open} onClick={()=>toggle(!open)}>
      {open?t("Скрыть снимки","Hide snapshots"):t("Показать снимки","Show snapshots")}</button>
      {open && <button className="bare" type="button" onClick={()=>reload(v=>v+1)}>{t("Обновить снимки","Refresh snapshots")}</button>}
    </div>
    {open && <NotebookPage key={pid+":"+revision} u={u} pid={pid}/>}
  </section>;
}
function NotebookPage({u,pid}:{u:User;pid:string}) {
  const read=useCallback((signal:AbortSignal)=>readGrantedPage<Snapshot>("snapshots",pid,{cursor:0,limit:2},signal),[pid]);
  const result=usePage(read,0,true),[kind,choose]=useState<Kind>("inventory");
  if(result.kind!=="ok") {
    const texts={
      loading:t("Загрузка снимков…","Loading snapshots…"),
      off:t("Нет разрешения на чтение снимков. Нужны разрешения статистики, истории и снимков инвентаря для этого профиля.",
        "No permission to read snapshots. This profile needs statistics, history and inventory snapshot permissions."),
      denied:t("Нет доступа к снимкам этого профиля.","Snapshots aren’t available for this profile."),
      changed:t("Разрешения профиля изменились. Обновите снимки.","Profile permissions changed. Refresh snapshots."),
      error:t("Не удалось прочитать снимки. Попробуйте обновить список.","Snapshots could not be loaded. Try refreshing the list."),
    };
    return <p role="status">{texts[result.kind]}</p>;
  }
  const {rows,next_cursor}=result.value;
  if(next_cursor!==null || rows.some(r=>!r || r.pid!==pid || !/^[a-f0-9]{32}$/.test(r.sid) ||
    !["inventory","collections"].includes(r.kind) || !safeEpoch(r.at) || !safeEpoch(r.expires) ||
    r.expires<r.at || !validSnapshotItems(r.items)) || new Set(rows.map(r=>r.kind)).size!==rows.length)
    return <p role="alert">{t("Некорректный ответ. Снимки не показаны.","Invalid response. No snapshots are displayed.")}</p>;
  const snapshot=rows.find(r=>r.kind===kind);
  return <>
    <div className="line wrap" role="group" aria-label={t("Тип снимка","Snapshot type")}>
      {(["inventory","collections"] as Kind[]).map(k=><button type="button" key={k} className={kind===k?"on":"bare"} aria-pressed={kind===k} onClick={()=>choose(k)}>{title(k)}</button>)}
    </div>
    {snapshot?<Items key={kind+":"+snapshot.sid+":"+snapshot.at} row={snapshot} u={u}/>:
      <p role="status">{t("Принятого снимка этого типа нет. Значения неизвестны.","No accepted snapshot of this type. Counts are unknown.")}</p>}
  </>;
}
function Items({row,u}:{row:Snapshot;u:User}) {
  const [query,filter]=useState(""),[page,setPage]=useState(0);
  const keys=Object.keys(row.items).sort((a,b)=>Number(a)-Number(b));
  const exact=keys.filter(k=>!query || k===query), per=20,offset=Math.max(0,Math.min(page,Math.ceil(exact.length/per)-1))*per;
  const local=(u.appearance?.numbers && u.appearance.numbers!=="auto")?u.appearance.numbers:u.lang;
  return <div data-snapshot-kind={row.kind}>
    <p>{t("Источник: снимок профиля, принятый W2 API.","Source: profile snapshot accepted by the W2 API.")}<br/>
      <time dateTime={new Date(row.at*1000).toISOString()}>{new Date(row.at*1000).toLocaleString(u.lang,{timeZone:u.tz,timeZoneName:"short"})}</time><br/>
      <small>{t("Возраст по часам браузера","Age by browser clock")}: {age(row.at)}</small></p>
    <p className="live-note">{t("Показаны только присланные ID и счётчики. Отсутствующий ID не означает ноль. Игровые названия и единицы не подтверждены.",
      "Only submitted IDs and counters are shown. An absent ID is not a zero count. Game names and units are unverified.")}</p>
    {keys.length>0 && <label>{t("Точный ID","Exact ID")}
      <input type="search" inputMode="numeric" maxLength={6} value={query} onChange={e=>{if(/^\d{0,6}$/.test(e.target.value)){filter(e.target.value);setPage(0);}}}
        placeholder={t("Все ID","All IDs")}/></label>}
    {!keys.length?<p>{t("Снимок получен без пар ID–значение. Полнота неизвестна.","The snapshot contains no ID/count pairs. Completeness is unknown.")}</p>:
      !exact.length?<p role="status">{t("Для этого ID измерение отсутствует. Количество неизвестно.","This ID was not observed. Its count is unknown.")}</p>:
      <table className="snapshot-table"><caption>{title(row.kind)} · {t("записей в снимке","records in snapshot")}: {keys.length}</caption>
        <thead><tr><th scope="col">ID</th><th scope="col">{t("Значение счётчика","Recorded count")}</th></tr></thead>
        <tbody>{exact.slice(offset,offset+per).map(k=><tr key={k}><th scope="row">{k}</th><td>{BigInt(row.items[k]).toLocaleString(local)}</td></tr>)}</tbody>
      </table>}
    {exact.length>per && <div className="line wrap">
      <button type="button" className="bare" disabled={!offset} onClick={()=>setPage(n=>n-1)}>{t("Назад","Previous")}</button>
      <small>{offset+1}–{Math.min(offset+per,exact.length)} / {exact.length}</small>
      <button type="button" className="bare" disabled={offset+per>=exact.length} onClick={()=>setPage(n=>n+1)}>{t("Далее","Next")}</button>
    </div>}
  </div>;
}
