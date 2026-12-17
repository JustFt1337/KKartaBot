import { useCallback, useEffect, useState } from "react";
import { api, type User } from "./api";
import { amount } from "./live-format";
import { t } from "./ui";
import { HoneyPlot, type Sample } from "./honey-plot";
import { SessionCompare, type Session } from "./session-compare";

type Pref = { rev: number; stats: boolean; history: boolean };
type Raw = { sid: string; at: number; honey: string | null };
type Hour = { sid: string; at: number; last: string | null; last_at: number | null };
type Page<T> = { rev: number; rows: T[]; next_cursor: number | null };
type Read<T> = { kind: "ok"; value: Page<T> } | { kind: "off" | "changed" };
type Result<T> = Read<T> | { kind: "loading" | "error" | "denied" };
type Invalid = "off" | "changed" | "denied";
const safeEpoch = (v: unknown): v is number => typeof v === "number" && Number.isSafeInteger(v) && v >= 0 && v <= 2 ** 40;

async function historyRead<T>(op: "range" | "sessions-list", pid: string, args: Record<string, unknown>, signal: AbortSignal, rev?: number): Promise<Read<T>> {
  const prefs = await api<Pref>("w2/preferences", { pid }, signal);
  if (!prefs.stats || !prefs.history) return { kind: "off" };
  if (rev !== undefined && prefs.rev !== rev) return { kind: "changed" };
  const page = await api<Page<T>>("w2/" + op, { ...args, pid }, signal);
  if (!Array.isArray(page.rows) || page.rows.length > Number(args.limit) ||
      !(page.next_cursor === null || (Number.isSafeInteger(page.next_cursor) && page.next_cursor > Number(args.cursor))))
    throw Error("invalid_history_page");
  return prefs.rev === page.rev ? { kind: "ok", value: page } : { kind: "changed" };
}
function usePage<T>(read: (signal: AbortSignal) => Promise<Read<T>>, refresh: number, watch: boolean) {
  const [result, set] = useState<Result<T>>({ kind: "loading" });
  useEffect(() => {
    let active: AbortController | undefined, disposed = false, timer: ReturnType<typeof setTimeout>;
    const clear = () => { clearTimeout(timer); active?.abort(); active = undefined; };
    const load = async () => {
      if (disposed || document.visibilityState !== "visible" || active) return;
      const request = new AbortController();
      active = request;
      const valid = () => !disposed && active === request && !request.signal.aborted;
      let repeat = watch;
      try {
        const next = await read(request.signal);
        if (valid()) set(next);
      } catch (e) {
        if (valid()) {
          const denied = [401,403,404].includes((e as {status?: number}).status ?? 0);
          repeat = false;
          set({ kind: denied ? "denied" : "error" });
        }
      } finally {
        if (valid()) {
          active = undefined;
          if (repeat) timer = setTimeout(load, 60000 + Math.random() * 5000);
        }
      }
    };
    const visible = () => {
      clear(); set({ kind: "loading" });
      if (document.visibilityState === "visible") void load();
    };
    visible();
    document.addEventListener("visibilitychange", visible);
    return () => { disposed = true; clear(); document.removeEventListener("visibilitychange", visible); };
  }, [read, refresh, watch]);
  return result;
}
function Status({ state }: { state: Exclude<Result<never>["kind"], "ok"> }) {
  const text = {
    loading: t("Загрузка…", "Loading…"),
    off: t("История для этого профиля выключена. Данные не запрашиваются.", "History is off for this profile. Historical data is not requested."),
    changed: t("Разрешения профиля изменились. Обновите список сессий.", "Profile permissions changed. Refresh the session list."),
    error: t("Не удалось загрузить историю. Попробуйте обновить список.", "History could not be loaded. Try refreshing the list."),
    denied: t("История сейчас недоступна для этого аккаунта.", "History is unavailable for this account."),
  };
  return <p role="status">{text[state]}</p>;
}
const stamp = (s: number, u: User) =>
  new Date(s * 1000).toLocaleString(u.lang, { timeZone: u.tz, timeZoneName: "short" });

export function SessionHistory({ u, pid }: { u: User; pid: string }) {
  const [refresh, reload] = useState(0), [offset, setOffset] = useState(0);
  return <section className="live-overview history-pane" data-live="history" aria-labelledby="history-title">
    <div className="line spread"><h2 id="history-title">{t("История сессий", "Session history")}</h2>
      <button type="button" className="bare" onClick={() => reload(v => v + 1)}>{t("Обновить список", "Refresh list")}</button></div>
    <p>{t("Только сессии, для которых было разрешено хранение истории.", "Only sessions recorded with history enabled appear here.")}</p>
    <SessionList key={pid + ":" + offset + ":" + refresh} u={u} pid={pid} offset={offset} setOffset={setOffset}/>
    <a href="/stats">{t("Разрешения и отчёты", "Permissions and reports")} →</a>
  </section>;
}
function SessionList({ u, pid, offset, setOffset }: { u: User; pid: string; offset: number; setOffset: (n: number) => void }) {
  const read = useCallback((signal: AbortSignal) => historyRead<Session>("sessions-list",pid,{ cursor: offset, limit: 25 },signal),[pid,offset]);
  const result = usePage(read, 0, true);
  const [choice, choose] = useState("");
  const [blocked, invalidate] = useState<Invalid | null>(null);
  if (blocked) return <Status state={blocked}/>;
  if (result.kind !== "ok") return <Status state={result.kind}/>;
  const page = result.value;
  if (page.rows.some(s => !s || !/^[a-f\d]{32}$/.test(s.sid) || !safeEpoch(s.started) ||
        !(s.last_at === null || safeEpoch(s.last_at)) || !(s.ended === null || safeEpoch(s.ended)))) return <Status state="error"/>;
  const selected = page.rows.find(s => s.sid === choice) ?? page.rows[0];
  return <>
    <div className="line wrap history-controls">
      {page.rows.length > 0 && <label>{t("Сессия", "Session")}
        <select value={selected.sid} onChange={e => choose(e.target.value)}>
          {page.rows.map((s, i) => <option key={s.sid} value={s.sid}>#{offset+i+1} · {stamp(s.started,u)}</option>)}
        </select></label>}
      {offset > 0 && <button className="bare" onClick={() => setOffset(Math.max(0,offset-25))}>{t("Предыдущие сессии", "Previous sessions")}</button>}
      {page.next_cursor !== null && <button className="bare" onClick={() => setOffset(page.next_cursor!)}>{t("Следующие сессии", "Next sessions")}</button>}
    </div>
    {!selected ? <p>{t("Сохранённых сессий нет.", "No recorded sessions.")}</p> :
      <div key={selected.sid + ":" + page.rev}>
        <SessionCompare a={selected} page={page.rows} u={u} offset={offset}/>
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
    <p>{t("Начало", "Start")} · {stamp(session.started,u)}<br/>{t("Конец", "End")} · {session.ended == null
      ? t("не зафиксирован", "not recorded") : stamp(session.ended,u)}</p>
    <h3>{t("Баланс мёда", "Honey balance")}</h3>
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
  const read = useCallback((signal: AbortSignal) => historyRead<Raw|Hour>("range",pid,{ sid, from:start, to:end, step, cursor:offset, limit:500 },signal,rev),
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
