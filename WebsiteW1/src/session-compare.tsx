import { useState } from "react";
import type { User } from "./api";
import { amount } from "./live-format";
import { t } from "./ui";

// Values are the owner API's summaries for recorded sessions of ONE profile.
export type Session = { sid: string; started: number; last_at: number | null; ended: number | null;
  net: string | null; honey_hour: string | null; elapsed: number | null; balance: string | null };
type Pair = { metric: string; a: string | null; b: string | null; withDelta: boolean };
const exactRate = (x: unknown) => typeof x === "string" && x.length <= 100 && /^-?\d+(?:\.\d+)?(?:E[+-]?\d{1,2})?$/i.test(x) ? x : "—";
const signedInteger = /^-?(?:0|[1-9]\d{0,30})$/;
function change(a: string | null, b: string | null, lang: string) {
  if (typeof a!=="string" || typeof b!=="string" || !signedInteger.test(a) || !signedInteger.test(b)) return "—";
  const difference=BigInt(b)-BigInt(a);
  return (difference>0n?"+":"")+amount(difference.toString(),lang);
}
const seconds = (x: number | null) => typeof x === "number" && Number.isSafeInteger(x) && x >= 0 ? String(x) : null;

export function SessionCompare({ a, page, u, offset }: { a: Session; page: Session[]; u: User; offset: number }) {
  const [open, toggle] = useState(false), [sid, select] = useState("");
  const other = page.filter(s => s.sid !== a.sid), b = other.find(s=>s.sid===sid);
  const numberLocale=u.appearance?.numbers && u.appearance.numbers!=="auto"?u.appearance.numbers:u.lang;
  const title=(s:Session)=>new Date(s.started*1000).toLocaleString(u.lang,{timeZone:u.tz,timeZoneName:"short"})+" · …"+s.sid.slice(-6);
  const pairs: Pair[]= b ? [
    {metric:t("Последний баланс · мёд","Last balance · honey"),a:a.balance,b:b.balance,withDelta:true},
    {metric:t("Нетто сессии · мёд","Session net · honey"),a:a.net,b:b.net,withDelta:true},
    {metric:t("Среднее нетто · мёд/ч","Net rate · honey/h"),a:a.honey_hour,b:b.honey_hour,withDelta:false},
    {metric:t("Окно наблюдений · с","Observed span · s"),a:seconds(a.elapsed),b:seconds(b.elapsed),withDelta:true},
  ] : [];
  return <div className="history-compare" data-live="compare">
    <button className="bare" type="button" aria-expanded={open} onClick={()=>{toggle(!open);select("");}}>
      {open?t("Закрыть сравнение","Close comparison"):t("Сравнить две сессии","Compare two sessions")}
    </button>
    {open && <>
      <p>{t("Сессия A", "Session A")}: {title(a)}</p>
      {other.length ? <label>{t("Сессия B · тот же профиль","Session B · same profile")}
        <select name="comparison" value={sid} onChange={e=>select(e.target.value)}>
          <option value="">{t("Выберите вторую сессию", "Choose another session")}</option>
          {other.map(s=><option key={s.sid} value={s.sid}>#{offset+page.indexOf(s)+1} · {title(s)}</option>)}
        </select>
      </label> : <p>{t("На этой странице нет второй сохранённой сессии.", "There is no second recorded session on this page.")}</p>}
      <p className="live-note">{t("Выбор ограничен текущей страницей этого профиля. Другие профили не запрашиваются.",
        "Choose from this page of the profile’s history. No other profiles are queried.")}</p>
      {b && <>
        <dl>{pairs.map(row=><div className="compare-row" data-wide={Math.max(String(row.a??"").length,String(row.b??"").length)>15 || undefined} key={row.metric}>
          <dt>{row.metric}</dt>
          <dd><span>A</span><strong>{amount(row.a,numberLocale)}</strong></dd>
          <dd><span>B</span><strong>{amount(row.b,numberLocale)}</strong></dd>
          {row.withDelta && <dd><span>B − A</span><strong>{change(row.a,row.b,numberLocale)}</strong></dd>}
        </div>)}</dl>
        <p className="live-note">{t("Почасовые значения взяты с сервера и округлены для показа. Окно наблюдений не равно времени игры; прочерк означает, что измерения нет.",
          "Hourly rates come from the server and are rounded for display. Observed span is not playtime; a dash means not measured.")}</p>
        <details><summary>{t("Точные значения мёда в час", "Exact honey-per-hour values")}</summary>
          <p>A: <code>{exactRate(a.honey_hour)}</code><br/>B: <code>{exactRate(b.honey_hour)}</code></p>
        </details>
      </>}
    </>}
  </div>;
}
