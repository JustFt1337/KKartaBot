import { useCallback, useEffect, useState } from "react";
import type { User } from "./api";
import { readGrantedPage, safeEpoch, usePage, type Result } from "./owner-page";
import { amount } from "./live-format";
import { t } from "./ui";
import { HoneyPlot, type Sample } from "./honey-plot";
import { type Session } from "./session-compare";

type Raw = { sid: string; at: number; honey: string | null };
type Hour = { sid: string; at: number; last: string | null; last_at: number | null };
type Invalid = "off" | "changed" | "denied";
function Status({ state }: { state: Exclude<Result<never>["kind"], "ok"> }) {
  const text = {
    loading: t("Загрузка…", "Loading…"),
    off: t("История для этого профиля выключена. Данные не запрашиваются.", "History is off for this profile. Historical data is not requested."),
    changed: t("Разрешения профиля изменились. Откройте обзор повторно.", "Profile permissions changed. Reopen the overview."),
    error: t("Не удалось загрузить историю. Откройте обзор повторно.", "History could not be loaded. Reopen the overview."),
    denied: t("История сейчас недоступна для этого аккаунта.", "History is unavailable for this account."),
  };
  return <p role="status">{text[state]}</p>;
}
const stamp = (s: number, u: User) =>
  new Date(s * 1000).toLocaleString(u.lang, { timeZone: u.tz, timeZoneName: "short" });

export function SessionHistory({ u, pid }: { u: User; pid: string }) {
  return <section className="live-overview history-pane" data-live="history" aria-labelledby="history-title">
    <h2 id="history-title">{t("Динамика баланса", "Balance over time")}</h2>
    <SessionList key={pid} u={u} pid={pid}/>
  </section>;
}
function SessionList({ u, pid }: { u: User; pid: string }) {
  const read = useCallback((signal: AbortSignal) => readGrantedPage<Session>("sessions-list",pid,{ cursor: 0, limit: 1 },signal),[pid]);
  const result = usePage(read, 0, true);
  const [blocked, invalidate] = useState<Invalid | null>(null);
  if (blocked) return <Status state={blocked}/>;
  if (result.kind !== "ok") return <Status state={result.kind}/>;
  const page = result.value;
  if (page.rows.some(s => !s || !/^[a-f\d]{32}$/.test(s.sid) || !safeEpoch(s.started) ||
        !(s.last_at === null || safeEpoch(s.last_at)) || !(s.ended === null || safeEpoch(s.ended)))) return <Status state="error"/>;
  const selected = page.rows[0];
  return <>{!selected ? <p>{t("Нет сохранённых наблюдений.", "No recorded observations.")}</p> :
      <div key={selected.sid + ":" + page.rev}>
        <SessionDetail u={u} pid={pid} session={selected} rev={page.rev} invalidate={invalidate}/>
      </div>}
  </>;
}
const WINDOWS = [
  { span: 900, step: "raw", ru: "15 мин", en: "15 min" },
  { span: 3600, step: "raw", ru: "1 час", en: "1 hour" },
  { span: 86400, step: "hour", ru: "24 часа", en: "24 hours" },
  { span: 7 * 86400, step: "hour", ru: "7 дней", en: "7 days" },
] as const;
function SessionDetail({ u, pid, session, rev, invalidate }: { u: User; pid: string; session: Session; rev: number; invalidate: (value: Invalid) => void }) {
  const [index, setIndex] = useState(0);
  const q = WINDOWS[index], anchor = session.last_at ?? session.ended ?? session.started;
  const to = q.step === "raw" ? anchor + 1 : (Math.floor(anchor / 3600) + 1) * 3600;
  return <>
    <div className="line wrap history-controls" role="group" aria-label={t("Период", "Period")}>
      {WINDOWS.map((w, i) => <button key={w.span} type="button" className={index === i ? "on" : "bare"} aria-pressed={i===index}
        onClick={() => setIndex(i)}>{t(w.ru,w.en)}</button>)}
    </div>
    <Range key={[session.sid,rev,index,to].join(":")} u={u} pid={pid} rev={rev} sid={session.sid}
      start={Math.max(0,to-q.span)} end={to} step={q.step} invalidate={invalidate}/>
  </>;
}
type RangeProps = { u: User; pid: string; rev: number; sid: string; start: number; end: number; step: "raw" | "hour"; invalidate: (value: Invalid) => void };
function Range(props: RangeProps) {
  const [offset,setOffset] = useState(0);
  return <RangePage key={offset} {...props} offset={offset} setOffset={setOffset}/>;
}
function RangePage({u,pid,rev,sid,start,end,step,offset,setOffset,invalidate}: RangeProps & { offset: number; setOffset: (n: number) => void }) {
  const read = useCallback((signal: AbortSignal) => readGrantedPage<Raw|Hour>("range",pid,{ sid, from:start, to:end, step, cursor:offset, limit:500 },signal,rev),
    [pid,rev,sid,start,end,step,offset]);
  const result = usePage(read,0,false);
  useEffect(() => {
    if (result.kind === "off" || result.kind === "denied" || result.kind === "changed") invalidate(result.kind);
  }, [result.kind, invalidate]);
  if (result.kind !== "ok") return <Status state={result.kind}/>;
  const page = result.value, samples: Sample[] = [];
  for (const row of page.rows) {
    if (!row || row.sid !== sid || !safeEpoch(row.at) || row.at < start || row.at >= end ||
        (step === "raw" ? !("honey" in row) : !("last" in row))) return <Status state="error"/>;
    const at = "honey" in row ? row.at : row.last_at ?? row.at;
    const value = "honey" in row ? row.honey : row.last;
    if (!safeEpoch(at) || at < start || at >= end || (samples.length && samples[samples.length-1].at >= at) ||
        !(value === null || (typeof value === "string" && /^(?:0|[1-9]\d{0,29})$/.test(value)))) return <Status state="error"/>;
    samples.push({at,value});
  }
  const numbers = u.appearance?.numbers && u.appearance.numbers !== "auto" ? u.appearance.numbers : u.lang;
  return <div data-live="series">
    <p>{stamp(start,u)} – {stamp(end-1,u)}</p>
    <p className="live-note">{step === "raw" ? t("Измерения. Разрывы длиннее минуты не соединяются.", "Raw observations. Gaps longer than one minute are not connected.")
      : t("Последнее известное измерение каждого часа UTC. Пропуски не заполняются.", "Last known observation per UTC hour. Gaps are not filled.")}</p>
    <HoneyPlot samples={samples} raw={step==="raw"} start={start} end={end} formatTime={at => stamp(at,u)}
      formatAmount={v => amount(v,numbers)} />
    {(offset>0 || page.next_cursor!==null) && <div className="line wrap history-controls">
      <small>{t("Точки на этой странице", "Points on this page")}: {offset+1}–{offset+samples.length}</small>
      {offset>0 && <button className="bare" onClick={()=>setOffset(Math.max(0,offset-500))}>{t("Предыдущие точки", "Earlier points")}</button>}
      {page.next_cursor!==null && <button className="bare" onClick={()=>setOffset(page.next_cursor!)}>{t("Следующие точки", "More points")}</button>}
    </div>}
  </div>;
}
