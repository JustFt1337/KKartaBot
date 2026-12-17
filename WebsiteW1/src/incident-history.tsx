import { useCallback, useState } from "react";
import type { User } from "./api";
import { readGrantedPage, safeEpoch, usePage } from "./owner-page";
import { t } from "./ui";

type Reason = "disconnect" | "kick" | "unknown";
type Receipt = { pid: string; id: string; at: number; expires: number; reason: Reason };
const LIMIT=25;
export function IncidentHistory({ u, pid }: { u: User; pid: string }) {
  const [open, toggle]=useState(false), [offset,setOffset]=useState(0), [refresh,reload]=useState(0);
  return <section className="live-overview incident-history" data-live="incidents" aria-labelledby="incidents-title">
    <div className="line spread"><h2 id="incidents-title">{t("Сообщения об отключениях", "Disconnect reports")}</h2>
      <span className="live-label">{t("Стенд W2","W2 lab")}</span></div>
    <p>{t("Только вручную отправленные диагностические сообщения этого профиля. Открытие списка ничего не отправляет.",
      "Only manual diagnostic reports for this profile. Opening this list does not send anything.")}</p>
    <div className="line wrap"><button type="button" className="bare" aria-expanded={open} onClick={()=>{setOffset(0);toggle(!open);}}>
      {open?t("Скрыть сообщения","Hide reports"):t("Показать сообщения","Show reports")}</button>
      {open && <button type="button" className="bare" onClick={()=>reload(v=>v+1)}>{t("Обновить сообщения","Refresh reports")}</button>}</div>
    {open && <Receipts key={[pid,offset,refresh].join(":")} u={u} pid={pid} cursor={offset} page={setOffset}/>}
  </section>;
}
function Receipts({ u, pid, cursor, page }: { u: User; pid: string; cursor: number; page: (n:number)=>void }) {
  const read=useCallback((signal:AbortSignal)=>readGrantedPage<Receipt>("reports",pid,{cursor,limit:LIMIT},signal),[pid,cursor]);
  const result=usePage(read,0,true);
  if (result.kind!=="ok") {
    const texts = {
      loading:t("Загрузка сообщений…","Loading reports…"),
      off:t("Диагностика этого профиля выключена. Сообщения не запрашиваются.","Diagnostics are off for this profile. No incident records are requested."),
      changed:t("Разрешения профиля изменились. Обновите список сообщений.","Profile permissions changed. Refresh the reports."),
      denied:t("Нет доступа к сообщениям этого профиля.","Reports aren’t available for this profile."),
      error:t("Не удалось загрузить сообщения. Попробуйте обновить список.","Reports could not be loaded. Try refreshing the list."),
    };
    return <p role="status">{texts[result.kind]}</p>;
  }
  const { rows, next_cursor:next }=result.value;
  const labels:Record<Reason,string>={disconnect:t("Отключение","Disconnect"),kick:t("Кик","Kick"),unknown:t("Причина не указана","Reason unknown")};
  if (rows.some(r=>!r || r.pid!==pid || typeof r.id!=="string" || !/^[a-f0-9]{32}$/.test(r.id) ||
      !safeEpoch(r.at) || !safeEpoch(r.expires) || r.expires<r.at ||
      !Object.prototype.hasOwnProperty.call(labels,r.reason)) ||
      new Set(rows.map(r=>r.id)).size!==rows.length)
    return <p role="alert">{t("Некорректный ответ. Записи не показаны.","Invalid response. No records are displayed.")}</p>;
  return <>
    <p className="live-note">{t("Указана причина из сообщения и время его получения сервером, а не проверенная причина или точный момент отключения. На этом стенде записи хранятся до 7 дней.",
      "The report states a reason and the server records when it received it. Neither proves the cause or exact time of a disconnect. The lab retains these records for up to 7 days.")}</p>
    {rows.length ? <ol className="incident-rows" aria-label={t("Полученные сообщения","Received reports")} start={cursor+1}>
      {rows.map(r=><li key={r.id}><span>{labels[r.reason]}</span><time dateTime={new Date(r.at*1000).toISOString()}>
        {new Date(r.at*1000).toLocaleString(u.lang,{timeZone:u.tz,timeZoneName:"short"})}</time></li>)}
    </ol> : <p>{t("Сообщений за срок хранения нет.","No reports within the retention window.")}</p>}
    <div className="line wrap">
      {cursor>0 && <button className="bare" type="button" onClick={()=>page(Math.max(0,cursor-LIMIT))}>{t("Предыдущие сообщения","Previous reports")}</button>}
      {next!==null && <button className="bare" type="button" onClick={()=>page(next)}>{t("Следующие сообщения","More reports")}</button>}
    </div>
  </>;
}
