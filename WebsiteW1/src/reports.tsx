import { useEffect, useState } from "react";
import { User, api } from "./api";
import { Flow } from "./auth";
import { t } from "./ui";
type Preferences = {
  rev: number;
  upload: boolean;
  auto: boolean;
  alerts: string[];
  visible: string[];
  quiet: [number, number] | null;
  tz: string;
  lang: "ru" | "en";
  last_seen: number | null;
  summary: Record<string, unknown> | null;
  status: string | null;
};
const clock = (n: number) =>
  String(Math.floor(n / 60)).padStart(2, "0") +
  ":" +
  String(n % 60).padStart(2, "0");
function ProfileReports({
  u,
  pid,
  flow,
}: {
  u: User;
  pid: string;
  flow: Flow;
}) {
  const [p, set] = useState<Preferences>(),
    [message, notify] = useState(""),
    [busy, lock] = useState(false);
  const load = () =>
    api<Preferences>("stats", { pid })
      .then(set)
      .catch((e) => notify(flow.errorText(e)));
  useEffect(() => {
    void load();
  }, [pid]);
  if (!p) return <p role="status">{message || t("Загрузка…", "Loading…")}</p>;
  const panels = {
    bag: t("Рюкзак", "Bag"),
    buffs: t("Усиления", "Buffs"),
    effects: t("Эффекты", "Effects"),
    planters: t("Кашпо", "Planters"),
    stats: t("Статистика", "Statistics"),
    session: t("Сессия", "Session"),
  };
  const alerts = {
    bag_full: t("Рюкзак заполнен", "Bag full"),
    planter_ready: t("Кашпо готово", "Planter ready"),
  };
  return (
    <>
      <p>
        {t("Последняя связь", "Last seen")} ·{" "}
        {p.last_seen
          ? new Date(p.last_seen * 1000).toLocaleString(u.lang, {
              timeZone: u.tz,
            })
          : "—"}
      </p>
      {p.summary ? (
        <details>
          <summary>
            {t("Последний отчёт", "Latest report")} · {p.status}
          </summary>
          <pre>{JSON.stringify(p.summary, null, 2)}</pre>
        </details>
      ) : (
        <p>{t("Отчётов пока нет", "No reports yet")}</p>
      )}
      <form
        key={p.rev}
        onSubmit={async (e) => {
          e.preventDefault();
          if (busy) return;
          const f = new FormData(e.currentTarget);
          if (
            p.upload &&
            !f.has("upload") &&
            !confirm(
              t(
                "Удалить последний отчёт и выключить приём?",
                "Delete the latest report and stop uploads?",
              ),
            )
          )
            return;
          const minutes = (name: string) => {
            const [h, m] = String(f.get(name)).split(":").map(Number);
            return h * 60 + m;
          };
          lock(true);
          try {
            await api("stats/configure", {
              pid,
              rev: p.rev,
              upload: f.has("upload"),
              auto: f.has("upload") && f.has("auto"),
              visible: f.getAll("visible"),
              alerts: f.has("upload") ? f.getAll("alerts") : [],
              quiet: f.has("quiet") ? [minutes("start"), minutes("end")] : null,
              tz: u.tz,
              lang: u.lang,
            });
            notify(t("Сохранено", "Saved"));
            await load();
          } catch (err) {
            notify(flow.errorText(err));
          } finally {
            lock(false);
          }
        }}
      >
        <label>
          <input type="checkbox" name="upload" defaultChecked={p.upload} />
          {t("Приём отчётов", "Accept reports")}
        </label>
        {!u.telegram && (
          <a href="/security">{t("Подключить Telegram", "Connect Telegram")}</a>
        )}
        <label>
          <input
            type="checkbox"
            name="auto"
            defaultChecked={p.auto}
            disabled={!u.telegram}
          />
          {t("Отправлять в Telegram", "Send to Telegram")}
        </label>
        <details>
          <summary>
            {t(
              "Разделы, уведомления и тихие часы",
              "Sections, alerts and quiet hours",
            )}
          </summary>
          {Object.entries(panels).map(([v, label]) => (
            <label key={v}>
              <input
                type="checkbox"
                name="visible"
                value={v}
                defaultChecked={p.visible.includes(v)}
              />
              {label}
            </label>
          ))}
          {Object.entries(alerts).map(([v, label]) => (
            <label key={v}>
              <input
                type="checkbox"
                name="alerts"
                value={v}
                disabled={!u.telegram}
                defaultChecked={p.alerts.includes(v)}
              />
              {label}
            </label>
          ))}
          <label>
            <input type="checkbox" name="quiet" defaultChecked={!!p.quiet} />
            {t("Тихие часы", "Quiet hours")} · {u.tz}
          </label>
          <label>
            {t("С", "From")}
            <input
              type="time"
              name="start"
              required
              defaultValue={clock(p.quiet?.[0] ?? 1320)}
            />
          </label>
          <label>
            {t("До", "Until")}
            <input
              type="time"
              name="end"
              required
              defaultValue={clock(p.quiet?.[1] ?? 420)}
            />
          </label>
        </details>
        <button className="primary" disabled={busy}>
          {t("Сохранить", "Save")}
        </button>
        <p role="status">{message}</p>
      </form>
    </>
  );
}
export function Reports({ u, flow }: { u: User; flow: Flow }) {
  const active = u.profiles.filter((x) => x.active);
  return (
    <>
      {u.pilot_profiles ? <p>{t("Статистика W2 подключается отдельно для каждого профиля. Обычные отчёты принимают только тестовые данные.", "Enable W2 statistics per profile. Classic reports accept only test data.")}</p> : <p>
        {t(
          "Бета принимает только синтетические отчёты. Хранится последний отчёт каждого профиля.",
          "Beta accepts synthetic reports only. Only the latest report per profile is retained.",
        )}
      </p>}
      {!active.length && (
        <a href="/profiles">{t("Настроить профили", "Manage profiles")}</a>
      )}
      {active.map((x) => (
        <section key={x.pid}>
          <h2>{x.name}</h2>
          <ProfileReports flow={flow} pid={x.pid} u={u} />
          {u.telemetry_lab && (!u.pilot_profiles || u.pilot_profiles.includes(x.pid)) && <LabConsent pilot={!!u.pilot_profiles} pid={x.pid} flow={flow} />}
        </section>
      ))}
    </>
  );
}

type Consent = {
  rev: number;
  stats: boolean;
  history: boolean;
  bag: boolean;
  inventory: boolean;
  diagnostics: boolean;
};

function LabConsent({ pid, flow, pilot }: { pid: string; flow: Flow; pilot: boolean }) {
  const [values, set] = useState<Consent>();
  const [message, notify] = useState("");
  const [busy, lock] = useState(false);
  useEffect(() => {
    let current = true;
    api<Consent>("w2/preferences", { pid })
      .then(p => { if (current) set(p); })
      .catch(e => notify(flow.errorText(e)));
    return () => { current = false; };
  }, [pid]);
  if (!values) return <p role="status">{message}</p>;
  const labels = {
    stats: t("Передача баланса мёда", "Upload honey balance"),
    bag: t("Пыльца и вместимость", "Pollen and capacity"),
    history: t("История за 48 ч, итоги и сессии за 30 дней", "48h detail, 30 days of totals and sessions"),
    inventory: t("Снимки до 30 дней · поле, инвентарь, амулеты, нектар, плантеры, квесты, Blender и магазин (нужна история)", "Snapshots for up to 30 days · field, inventory, amulets, nectar, planters, quests, Blender and shop (requires history)"),
    diagnostics: t("Ручные отчёты об отключении за 7 дней", "Manual disconnect reports for 7 days"),
  };
  return (
    <details data-lab="telemetry">
      <summary>{pilot ? t("Статистика W2", "W2 statistics") : t("Телеметрия на стенде", "Telemetry lab")}</summary>
      <p>{t("Разрешения профиля для всех его устройств. Запустите сбор отдельно в клиенте. Отзыв остановит передачу, старые записи останутся до истечения срока хранения.",
        "Profile permissions apply to all its devices. Start collection separately in the client. Revoking stops uploads and keeps existing records until expiry.")}</p>
      <form onSubmit={async event => {
        event.preventDefault();
        lock(true);
        try {
          const saved = await api<Consent>("w2/consent", { ...values, pid });
          set(saved);
          notify(t("Сохранено. Запустите передачу заново.", "Saved. Restart uploads in the client."));
        } catch (e) {
          notify(flow.errorText(e));
        } finally { lock(false); }
      }}>
        {(Object.keys(labels) as Array<keyof typeof labels>).map(key => (
          <label key={key}>
            <input type="checkbox" name={"lab-" + key} checked={values[key]}
              disabled={busy || (key==="inventory" && !values.history) || ((key === "bag" || key === "history") && !values.stats)}
              onChange={e => set(key === "stats" && !e.target.checked
                ? { ...values, stats: false, bag: false, history: false, inventory: false }
                : key==="history" && !e.target.checked ? {...values,history:false,inventory:false} : { ...values, [key]: e.target.checked })} />
            {labels[key]}
          </label>
        ))}
        <button className="primary" disabled={busy}>{t("Сохранить разрешения", "Save permissions")}</button>
        <p role="status">{message}</p>
      </form>
    </details>
  );
}
