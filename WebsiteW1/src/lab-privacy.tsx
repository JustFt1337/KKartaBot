import { useEffect, useRef, useState, type FormEvent } from "react";
import { api } from "./api";
import { t } from "./ui";
import { validCounter, validSnapshotItems } from "./snapshot-values";

type Scope = { pid: string; name: string };
type Mode = "closed" | "menu" | "export" | "erase";
type Revision = { rev: number; stats: boolean; history: boolean; bag: boolean; inventory: boolean; diagnostics: boolean };
type Section = "latest" | "sessions-list" | "range" | "snapshots" | "reports";
type Filters = { section: Section; cursor: number; limit: number; sid?: string; step?: "raw" | "hour"; from?: number; to?: number };
type ExportPage = { rev: number; rows: Record<string, unknown>[]; next_cursor: number | null };
type FileLink = { url: string; filename: string; next: number | null; size: number };

const sessionKeys = ["sid","started","last_rx","ended","last_at","balance","high","elapsed","net","honey_hour","coverage"];
const exportKeys = {
  latest: ["pid","sid","at","honey","pollen","capacity","expires","bag_percent","session","fresh"],
  "sessions-list": sessionKeys,
  raw: ["sid","at","honey","pollen","capacity","expires"],
  hour: ["sid","at","first_at","last_at","first","last","low","high","samples","known","covered","expires"],
  snapshots: ["pid","sid","kind","at","items","expires"],
  reports: ["pid","id","at","reason","expires"],
};
// A schema change requires review: never include newly added private columns by default.
function validateExportRow(row: Record<string,unknown>, section: Section, filter: Filters, pid: string) {
  const keys = section === "range" ? exportKeys[filter.step!] : exportKeys[section];
  const validate = (value: Record<string,unknown>, allowed: string[], nested = false) => {
    if (!value || Array.isArray(value) || typeof value !== "object"
      || Object.keys(value).some(k => !allowed.includes(k))) throw Error("export_schema_changed");
    for (const [k,v] of Object.entries(value)) {
      if (k === "pid") { if (v !== pid) throw Error("export_scope"); }
      else if (k === "sid" || k === "id") {
        if (typeof v !== "string" || !/^[a-f0-9]{32}$/.test(v) || (section==="range" && k==="sid" && v!==filter.sid)) throw Error("export_id");
      } else if (k === "fresh") { if (typeof v !== "boolean") throw Error("export_fresh"); }
      else if (k === "session" && !nested) { validate(v as Record<string,unknown>, sessionKeys, true); }
      else if (k === "kind") { if (v!=="inventory" && v!=="collections" && v!=="stock" && v!=="overview" && v!=="gear") throw Error("export_kind"); }
      else if (k === "reason") { if (v!=="disconnect" && v!=="kick" && v!=="unknown") throw Error("export_reason"); }
      else if (k === "items") {
        // The owner API decodes SQLite JSON text before returning its numeric ID/count map.
        if (section==="snapshots" && (row.kind==="stock" || row.kind==="overview" || row.kind==="gear")) {
          if (!v || typeof v!=="object" || Array.isArray(v) || Object.keys(v).some(k=>row.kind==="stock"
            ? !/^[a-z0-9_-]{1,48}$/i.test(k) || !validCounter((v as Record<string,unknown>)[k])
            : !["field","nectar","quests","amulets","shop","planters","blender"].includes(k))) throw Error("export_items");
        } else if (!validSnapshotItems(v)) throw Error("export_items");
      } else if (!(v === null || (typeof v==="number" && Number.isSafeInteger(v)) ||
          (typeof v==="string" && v.length<=100 && /^-?\d+(?:\.\d+)?(?:E[+-]?\d{1,2})?$/i.test(v)))) {
        throw Error("export_value");
      }
    }
  };
  if (section==="latest" || section==="snapshots" || section==="reports") {
    if (row.pid!==pid) throw Error("export_scope");
  } else if (typeof row.sid!=="string") throw Error("export_session");
  validate(row,keys);
}

// Use the existing owner API. A user action makes exactly one bounded request:
// do not automatically retry downloads or non-idempotent destructive requests.
function useAction() {
  const request = useRef<AbortController | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => () => { request.current?.abort(); request.current = null; }, []);
  return {
    busy,
    async run<T>(read: (signal: AbortSignal) => Promise<T>, done: (value: T) => void, fail: (err: unknown) => void) {
      if (request.current) return;
      const r = new AbortController();
      request.current = r;
      setBusy(true);
      try {
        const value = await read(r.signal);
        if (request.current === r) done(value);
      } catch (e) {
        if (request.current === r) fail(e);
      } finally {
        if (request.current === r) { request.current = null; setBusy(false); }
      }
    },
  };
}

function errorText(err: unknown) {
  const status = (err as {status?: number})?.status;
  if (status === 401 || status === 403) return t("Пароль не принят или сессия больше не даёт доступ.", "Password not accepted or session no longer has access.");
  if (status === 409) return t("Настройки профиля изменились. Подготовьте новый запрос.", "Profile settings changed. Prepare a new request.");
  if (status === 429) return t("Слишком много попыток. Подождите перед новым запросом.", "Too many attempts. Wait before trying again.");
  if (status === 404) return t("Лабораторный режим недоступен.", "The lab is unavailable.");
  return t("Не удалось подтвердить результат.", "The result could not be confirmed.");
}
function Password() {
  return <label>{t("Текущий пароль KK Account", "Current KK Account password")}
    <input required name="password" type="password" autoComplete="current-password" maxLength={128}/>
  </label>;
}
function takePassword(form: HTMLFormElement) {
  const input = form.elements.namedItem("password") as HTMLInputElement;
  const password = input.value;
  input.value = "";
  return password;
}
function Cancel({ close, busy }: { close: () => void; busy: boolean }) {
  return <button type="button" className="bare" disabled={busy} onClick={close}>{t("Отмена", "Cancel")}</button>;
}

export function LabPrivacy({ scope, invalidate }: { scope: Scope; invalidate: () => void }) {
  const [mode, setMode] = useState<Mode>("closed"), [notice, setNotice] = useState("");
  const go = (m: Mode) => { setNotice(""); setMode(m); };
  return <section className="live-overview lab-privacy" data-live="privacy" aria-labelledby="privacy-title">
    <h2 id="privacy-title">{t("Мои данные", "My data")}</h2>
    {mode === "closed" && <button className="bare" onClick={()=>go("menu")}>{t("Управление данными", "Manage data")}</button>}
    {mode === "menu" && <>
      <p>{t("Только данные телеметрии и диагностики выбранного профиля.", "Only telemetry and diagnostics for the selected profile.")}</p>
      <div className="line wrap">
        <button onClick={()=>go("export")}>{t("Экспорт в JSON", "Export JSON")}</button>
        <button className="bare" onClick={()=>go("erase")}>{t("Подготовить удаление…", "Prepare erasure…")}</button>
        <button className="bare" onClick={()=>go("closed")}>{t("Закрыть", "Close")}</button>
      </div>
    </>}
    {mode === "export" && <ExportPanel scope={scope} close={()=>go("menu")}/>}
    {mode === "erase" && <ErasePanel scope={scope} close={()=>go("menu")} invalidate={invalidate} finish={m=>{setMode("menu");setNotice(m);}}/>}
    {notice && <p role="status">{notice}</p>}
  </section>;
}

function ExportPanel({ scope, close }: { scope: Scope; close: () => void }) {
  const [section, setSection] = useState<Section>("latest"), [cursor, setCursor] = useState(0);
  const [file, setFile] = useState<FileLink | null>(null), [message, notify] = useState("");
  const action = useAction();
  useEffect(() => () => { if (file) URL.revokeObjectURL(file.url); }, [file]);
  const labels: Record<Section,string> = {
    latest: t("Последнее наблюдение", "Latest observation"), "sessions-list": t("Сохранённые сессии", "Recorded sessions"),
    range:t("Измерения сессии за период", "Session observations for a period"),
    snapshots:t("Снимки", "Snapshots"), reports:t("Диагностические инциденты", "Diagnostic incidents"),
  };
  function reset() { setFile(null); notify(""); }
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (action.busy) return;
    const node=e.currentTarget, data=new FormData(node);
    const filters: Filters = {section, cursor, limit:500};
    reset();
    if (!Number.isSafeInteger(cursor) || cursor<0 || cursor>10000000) return;
    if (section==="range") {
      const step = data.get("step") === "hour" ? "hour" : "raw";
      const from = Date.parse(String(data.get("from"))+"Z")/1000, to = Date.parse(String(data.get("to"))+"Z")/1000;
      const sid = String(data.get("sid") ?? "");
      if (!/^[a-f0-9]{32}$/.test(sid) || !Number.isSafeInteger(from) || !Number.isSafeInteger(to) ||
        from<0 || to<=from || to>2**40 || to-from>(step==="hour"?30*86400:48*3600)) {
        notify(t("Проверьте ID сессии и диапазон UTC: до 48 часов для измерений или 30 дней для итогов.",
          "Check the session ID and UTC interval: up to 48 hours for raw observations or 30 days for hourly data."));
        return;
      }
      Object.assign(filters,{sid,step,from,to});
    }
    const password=takePassword(node);
    void action.run(
      signal=>api<ExportPage>("w2/export",{pid:scope.pid,...filters,password},signal),
      page=>{
        if (!Array.isArray(page.rows) || page.rows.length>filters.limit || !Number.isSafeInteger(page.rev) ||
            !(page.next_cursor === null || (Number.isSafeInteger(page.next_cursor) && page.next_cursor>cursor && page.next_cursor<=10000000)) ||
            page.rows.some(r=>!r || typeof r!=="object" || ("pid" in r && r.pid!==scope.pid) || (section==="range" && r.sid!==filters.sid)))
          throw Error("invalid_export_scope");
        for (const row of page.rows) validateExportRow(row,section,filters,scope.pid);
        // Never serialize form data or HTTP envelopes. Password, cookie and CSRF are not export metadata.
        const content={schema:"karta.w2.export-page/1",profile_id:scope.pid,...filters,
          revision:page.rev,next_cursor:page.next_cursor,rows:page.rows};
        const url=URL.createObjectURL(new Blob([JSON.stringify(content,null,2)],{type:"application/json"}));
        const pid=scope.pid.replace(/[^a-zA-Z0-9_-]/g,"_").slice(0,64);
        setFile({url, filename:"karta-w2-"+pid+"-"+section+"-"+cursor+".json",next:page.next_cursor,size:page.rows.length});
      }, err=>notify(errorText(err))
    );
  }
  return <form className="privacy-form" onSubmit={submit} data-action="export">
    <p>{t("Экспорт одной страницы выбранного раздела (до 500 строк). Не полный архив. Загруженный JSON не зашифрован и останется на вашем устройстве.",
      "Export one page of the selected section (up to 500 rows), not a full archive. Downloaded JSON is unencrypted and stays on your device.")}</p>
    <p>{scope.name} · <code>{scope.pid}</code></p>
    <fieldset disabled={action.busy}>
      <label>{t("Раздел", "Section")}<select name="section" value={section} onChange={e=>{setSection(e.target.value as Section);setCursor(0);reset();}}>
        {(Object.keys(labels) as Section[]).map(k=><option key={k} value={k}>{labels[k]}</option>)}
      </select></label>
      {section==="range" && <fieldset onChange={()=>{setCursor(0);reset();}}>
        <legend>{t("Диапазон UTC, конец не включён", "UTC interval, end excluded")}</legend>
        <label>{t("ID из экспорта сессий", "ID from a sessions export")}<input name="sid" required minLength={32} maxLength={32} pattern="[a-f0-9]{32}"/></label>
        <label>{t("С (UTC)", "From (UTC)")}<input name="from" type="datetime-local" step="1" required/></label>
        <label>{t("До (UTC)", "To (UTC)")}<input name="to" type="datetime-local" step="1" required/></label>
        <label>{t("Шаг", "Step")}<select name="step"><option value="raw">{t("Измерения", "Raw observations")}</option><option value="hour">{t("Час", "Hourly")}</option></select></label>
      </fieldset>}
      <label>{t("Начальная позиция страницы", "Page offset")}<input name="cursor" type="number" step={1} min={0} max={10000000} required value={cursor}
        onChange={e=>{setCursor(Number(e.target.value));reset();}}/></label>
      <Password/>
    </fieldset>
    <div className="line wrap"><button type="submit" className="primary" disabled={action.busy}>{t("Подготовить страницу JSON", "Prepare JSON page")}</button>
      <Cancel close={close} busy={action.busy}/></div>
    {message && <p role="alert">{message}</p>}
    {file && <div className="privacy-download"><p role="status">{t("Строк на странице", "Rows in this page")}: {file.size}</p>
      <a href={file.url} download={file.filename}>{t("Скачать эту страницу JSON", "Download this JSON page")}</a>
      {file.next!==null && <button type="button" className="bare" onClick={()=>{setCursor(file.next!);reset();}}>{t("Следующая страница", "Next page")} · {file.next}</button>}
    </div>}
  </form>;
}

function ErasePanel({ scope, close, invalidate, finish }: { scope: Scope; close: () => void; invalidate: () => void; finish: (s: string) => void }) {
  const [rev, setRev] = useState<number | null>(null), [typed, type] = useState(""), [understood, check] = useState(false);
  const [message, notify] = useState("");
  const action=useAction(), phrase=t("УДАЛИТЬ","ERASE")+" "+scope.pid.slice(-6);
  const prep = () => { notify(""); setRev(null); type(""); check(false);
    void action.run(signal=>api<Revision>("w2/preferences",{pid:scope.pid},signal),p=>{
      if(!Number.isSafeInteger(p.rev)||p.rev<0) throw Error("invalid_revision");
      setRev(p.rev);
    },e=>notify(errorText(e)));
  };
  function erase(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (action.busy || rev===null || !understood || typed!==phrase) return;
    const expected=rev, password=takePassword(e.currentTarget);
    void action.run(signal=>api<Revision>("w2/erase",{pid:scope.pid,rev:expected,password},signal),p=>{
      if(p.rev!==expected+1 || ["stats","history","bag","inventory","diagnostics"].some(k=>p[k as keyof Revision]!==false))
        throw Error("unconfirmed_erase");
      invalidate(); finish(t("Данные W2 выбранного профиля удалены из текущей базы. Разрешения выключены.",
        "W2 data for the selected profile was erased from the current database. Permissions are off."));
    },err=>{
      setRev(null); type(""); check(false); invalidate();
      const status=(err as {status?: number})?.status;
      notify([400,401,403,404,409,422,429].includes(status??0) ? errorText(err) :
        t("Не удалось подтвердить удаление. Операция могла завершиться. Проверьте данные профиля перед новой попыткой.",
          "Erasure could not be confirmed and may have completed. Check the profile data before making another attempt."));
    });
  }
  return <div data-action="erase" className="privacy-form">
    <p><strong>{scope.name}</strong> · <code>{scope.pid}</code></p>
    <p>{t("Будут удалены только W2-данные этого профиля в текущей базе: наблюдения, сохранённые сессии, снимки и диагностика. Их разрешения выключатся. Аккаунт, другие профили, резервные копии и уже скачанные файлы не изменятся.",
      "Only this profile’s W2 data in the current database will be erased: observations, saved sessions, snapshots and diagnostics. Its permissions will be turned off. The account, other profiles, backups and previously downloaded files are unaffected.")}</p>
    {rev===null ? <div className="line wrap"><button type="button" disabled={action.busy} onClick={prep}>{t("Проверить выбранный профиль", "Verify selected profile")}</button>
      <Cancel close={close} busy={action.busy}/></div> :
      <form className="privacy-form" onSubmit={erase}>
        <fieldset disabled={action.busy}>
          <label>{t("Для подтверждения введите", "To confirm, type")} <code>{phrase}</code>
            <input name="confirmation" autoComplete="off" spellCheck={false} required value={typed} onChange={e=>type(e.target.value)}/></label>
          <label className="privacy-ack"><input type="checkbox" name="ack" checked={understood} required onChange={e=>check(e.target.checked)}/>
            {t("Я понимаю, что это не просто отключение истории.", "I understand this does more than turn history off.")}</label>
          <Password/>
        </fieldset>
        <div className="line wrap"><Cancel close={close} busy={action.busy}/>
          <button type="submit" className="bare danger" disabled={action.busy || !understood || typed!==phrase}>{t("Удалить данные этого профиля", "Erase this profile’s data")}</button></div>
      </form>}
    {message && <p role="alert">{message}</p>}
  </div>;
}
