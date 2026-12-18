import { amount } from "./live-format";
import { observedCoverage } from "./observed-coverage";
import { useEffect, useState } from "react";
import { api, type User } from "./api";
import { t } from "./ui";
import "./live-overview.css";

type Session = {
  ended: number | null;
  net: string | null;
  honey_hour: string | null;
  coverage: string | null;
};
type Row = {
  pid: string; at: number; honey: string | null; pollen: string | null; capacity: string | null;
  bag_percent?: string | null; session?: Session; fresh?: boolean;
};
type View =
  | { kind: "loading" | "disabled" | "denied" | "empty" | "error" | "unavailable" }
  | { kind: "ready"; row: Row; bag: boolean };
type Permissions = { rev: number; stats: boolean; bag: boolean };
type Latest = { rev: number; rows: Row[]; next_cursor: number | null };
function verifiedConsent(p: Permissions) {
  if (!p || !Number.isSafeInteger(p.rev) || p.rev < 0 ||
      typeof p.stats !== "boolean" || typeof p.bag !== "boolean") throw Error("invalid_consent");
  return p;
}

function useLive(pid: string, auto: boolean, attempt: number): View {
  const [view, setView] = useState<View>({ kind: "loading" });
  useEffect(() => {
    let disposed = false, timer: ReturnType<typeof setTimeout> | undefined;
    let active: AbortController | undefined, revision: Permissions | undefined, failures = 0;
    const stop = () => {
      clearTimeout(timer);
      timer = undefined;
      active?.abort();
      active = undefined;
    };
    const read = async () => {
      if (disposed || document.visibilityState !== "visible" || active) return;
      const request = new AbortController();
      active = request;
      const valid = () => !disposed && active === request && !request.signal.aborted;
      const show = (next: View) => { if (valid()) setView(next); };
      let retry = true;
      try {
        const prefs = () => api<Permissions>("w2/preferences", { pid }, request.signal);
        if (!revision || !revision.stats) {
          const value = await prefs();
          if (!valid()) return;
          revision = verifiedConsent(value);
        }
        if (!revision.stats) { failures = 0; show({ kind: "disabled" }); return; }
        const data = await api<Latest>("w2/latest", { pid, limit: 1 }, request.signal);
        if (!valid()) return;
        // Never paint a response read under a different consent revision.
        if (data.rev !== revision.rev) {
          show({ kind: "loading" });
          const value = await prefs();
          if (!valid()) return;
          revision = verifiedConsent(value);
          if (!value.stats) { failures = 0; show({ kind: "disabled" }); return; }
          if (data.rev !== value.rev) throw Error("revision_changed");
        }
        if (!Array.isArray(data.rows) || data.rows.length > 1 || data.next_cursor !== null) throw Error("invalid_latest");
        const row = data.rows[0];
        if (data.rows.length && (!row || row.pid !== pid || !Number.isSafeInteger(row.at) || row.at < 0 || row.at > 2 ** 40))
          throw Error("invalid_latest");
        show(row ? { kind: "ready", row, bag: revision.bag } : { kind: "empty" });
        failures = 0;
      } catch (e) {
        if (!valid()) return;
        const status = (e as { status?: number }).status;
        failures += 1;
        revision = undefined;
        retry = status !== 401 && status !== 403 && status !== 404;
        show({ kind: status === 401 || status === 403 ? "denied" : status === 404 ? "unavailable" : "error" });
      } finally {
        if (valid()) {
          active = undefined;
          if (auto && retry && document.visibilityState === "visible")
            timer = setTimeout(read, Math.min(300000, 30000 * 2 ** Math.min(failures, 4)) + Math.random() * 3000);
        }
      }
    };
    const visibility = () => {
      stop();
      revision = undefined;
      setView({ kind: "loading" });
      if (document.visibilityState === "visible") void read();
    };
    setView({ kind: "loading" });
    document.addEventListener("visibilitychange", visibility);
    void read();
    return () => { disposed = true; stop(); document.removeEventListener("visibilitychange", visibility); };
  }, [pid, auto, attempt]);
  return view;
}

export function LiveOverview({ u, pid }: { u: User; pid: string }) {
  const [auto, setAuto] = useState(true), [attempt, setAttempt] = useState(0);
  const view = useLive(pid, auto, attempt);
  const locale = u.appearance?.numbers && u.appearance.numbers !== "auto" ? u.appearance.numbers : u.lang;
  const texts = {
    loading: t("Загрузка наблюдений…", "Loading observations…"),
    disabled: t("Передача статистики выключена для этого профиля.", "Statistics uploads are off for this profile."),
    denied: t("Нет доступа к статистике профиля.", "You no longer have access to this profile’s statistics."),
    empty: t("Наблюдений пока нет. Если передача включена, запустите её также в клиенте.", "No observations yet. If uploads are enabled here, start them in the client as well."),
    unavailable: t("Стенд телеметрии недоступен.", "The telemetry lab is unavailable."),
    error: t("Не удалось обновить наблюдения. Данные не показаны.", "Observations could not be refreshed. No values are displayed."),
  };
  return <section className="live-overview" data-live="overview" aria-labelledby="latest-title">
    <div className="line spread"><h2 id="latest-title">{t("Сводка профиля", "Profile overview")}</h2>
      
    </div>
    <div className="line wrap live-controls">
      <label><input type="checkbox" checked={auto} onChange={e => setAuto(e.target.checked)} />
        {t("Автообновление · 30 с", "Auto-refresh · 30 s")}</label>
      <button type="button" className="bare" disabled={view.kind === "loading"}
        onClick={() => setAttempt(n => n + 1)}>{t("Обновить", "Refresh")}</button>
    </div>
    {view.kind !== "ready" ? <p role="status">{texts[view.kind]}</p> :
      <LiveValues row={view.row} bag={view.bag} locale={locale} u={u} />}
    <a href="/stats">{t("Разрешения и отчёты", "Permissions and reports")} →</a>
  </section>;
}

function LiveValues({ row, bag, locale, u }: { row: Row; bag: boolean; locale: string; u: User }) {
  const label = row.fresh === true ? t("Свежее наблюдение", "Fresh observation")
    : row.fresh === false ? t("Устаревшее наблюдение", "Stale observation")
    : t("Свежесть неизвестна", "Freshness unknown");
  const session = row.session;
  const coverage = observedCoverage(session?.coverage,locale);
  const rateLabel=t("Изменение мёда в час","Balance change per hour");
  const coverageLabel=t("Покрытие наблюдений","Observation coverage");
  const coverageValue=coverage.state==="unknown"?t("Неизвестно","Unknown"):
    coverage.state==="invalid"?t("Неизвестно · некорректное значение","Unknown · invalid value"):
    coverage.state==="partial"?coverage.share+" · "+t("частичное","partial"):
    coverage.state==="zero"?coverage.share+" · "+t("нет покрытых интервалов","no covered intervals"):
    coverage.state==="full"?coverage.share+" · "+t("всё окно","whole observed span"):"—";
  const metrics = [
    [t("Баланс мёда", "Honey balance"), amount(row.honey, locale)],
    [rateLabel, amount(session?.honey_hour, locale)],
    [coverageLabel,coverageValue],
    [t("Изменение за сессию", "Session balance change"), amount(session?.net, locale)],
    ...(bag ? [[t("Пыльца", "Pollen"), amount(row.pollen, locale)], [t("Вместимость", "Capacity"), amount(row.capacity, locale)],
      [t("Заполнение рюкзака", "Backpack fill"), row.bag_percent == null ? "—" : amount(row.bag_percent, locale) + "%"]] : []),
  ];
  return <>
    <p className="live-timestamp"><strong>{label}</strong> · <time dateTime={new Date(row.at * 1000).toISOString()}>
      {new Date(row.at * 1000).toLocaleString(u.lang, { timeZone: u.tz, timeZoneName: "short" })}
    </time></p>
    <dl className="live-values">{metrics.map(([name, value]) => <div key={name} data-coverage={name===coverageLabel?coverage.state:undefined}><dt>{name}</dt><dd aria-describedby={name===rateLabel||name===coverageLabel?"coverage-note":undefined}>{value}</dd></div>)}</dl>
    <details><summary>{t("Как читать покрытие?", "What does coverage mean?")}</summary><p id="coverage-note" className="live-note">{t(
      "Покрытие — доля окна с сохранёнными интервалами между измерениями мёда. Скорость берётся по крайним балансам: она может быть известна даже при пропусках. Это не время в игре.",
      "Coverage is the share of the observed span covered by retained honey intervals. The rate uses endpoint balances and can be known despite gaps. Neither is playtime.")}</p></details>
    <p className="live-note">{t("Прочерк означает, что измерения нет. Свежесть наблюдения не подтверждает, что игрок онлайн.",
      "A dash means no measurement. A fresh observation does not confirm the player is online.")}</p>
  </>;
}
