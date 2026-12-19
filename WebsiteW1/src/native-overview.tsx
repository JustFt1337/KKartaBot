import {Graph} from "./graph";
import { Avatar } from "./settings";
import { useId, useState, type ReactNode } from "react";
import { type User, api } from "./api";
import { useNative, type Profile } from "./native-data";
import { amount, compactDecimal, exactDecimal } from "./live-format";
import { observedCoverage } from "./observed-coverage";
import { Picture as Art } from "./picture";
import { canonical, entries, imageFor } from "./assets";
import { t, Icon } from "./ui";
import "../generated/overview.css";
const paths = {
  back: "M20 12H4m7-7-7 7 7 7",
  edit: "m4 16 12-12 4 4-12 12-5 1zM14 6l4 4",
  reload: "M20 10a8 8 0 1 0-1 7M20 4v6h-6",
  down: "m6 9 6 6 6-6",
  logs: "M8 6h13M8 12h13M8 18h13M3 6h.1M3 12h.1M3 18h.1",
  gem: "M3 9l4-5h10l4 5-9 12zM3 9h18M9 9l3 12 3-12-3-5z",
  mix: "M5 3h14l-2 12H7zM8 15l-2 6h12l-2-6M6 9h12",
  clock: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M12 6v6l4 2",
  honey: "M12 2l9 5v10l-9 5-9-5V7zM8 14l4 2 4-2",
  rate: "m3 17 6-6 4 4 8-9M14 6h7v7",
  drop: "M12 2Q5 10 5 14a7 7 0 1 0 14 0Q19 10 12 2M9 14q0 3 3 3",
  plant: "M12 21v-8Q3 14 3 5q9 0 9 8 0-10 10-10 0 9-10 10M5 21h14",
  star: "m12 2 3 7 7 1-5 5 1 7-6-4-6 4 1-7-5-5 7-1z",
  check: "M21 12a9 9 0 1 1-9-9q3 0 5 1M8 11l4 4L22 5",
  shop: "M3 10l2-7h14l2 7q-2 4-6 0-3 4-6 0-4 4-6 0M5 13v8h14v-8M10 21v-6h4v6",
  box: "M12 2l9 5v10l-9 5-9-5V7zM3 7l9 5 9-5M12 12v10M8 5l9 5",
};
type SymbolName = keyof typeof paths;
function Mark({ i }: { i: SymbolName }) {
  return (
    <svg
      aria-hidden
      width="18"
      height="18"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeLinecap="round"
      strokeLinejoin="round"
      strokeWidth="1.75"
    >
      <path d={paths[i]} />
    </svg>
  );
}
function Block({
  title,
  icon,
  note,
  children,
  fold = false,
}: {
  title: string;
  icon: SymbolName;
  note?: string;
  children: ReactNode;
  fold?: boolean;
}) {
  const [open, set] = useState(!fold);
  return (
    <details
      className={"ov-" + icon}
      open={open}
      onToggle={(e) => set(e.currentTarget.open)}
    >
      <summary>
        <Mark i={icon} />
        <h2>{title}</h2>
        <small>{note}</small>
        <Mark i="down" />
      </summary>
      {children}
    </details>
  );
}
const numberLocale = (u: User) =>
  u.appearance?.numbers && u.appearance.numbers !== "auto"
    ? u.appearance.numbers
    : u.lang;
function compact(value: string | null | undefined, u: User) {
  if (!value) return "—";
  const locale = numberLocale(u);
  return compactDecimal(value, locale);
}
function Exact({ value, u }: { value?: string | null; u: User }) {
  const [show, set] = useState(false);
  if (!value) return <>—</>;
  const exact = exactDecimal(value, numberLocale(u));
  return (
    <button
      className="exact"
      title={exact}
      aria-label={exact}
      onClick={() => set(!show)}
      onBlur={() => set(false)}
    >
      {compact(value, u)}
      {show && <span>{exact}</span>}
    </button>
  );
}
function bar(p: number, c: string) {
  return (
    <div className="track">
      <div style={{ width: Math.min(100, p) + "%", background: c }} />
    </div>
  );
}
const clock = (s?: number) =>
  s == null
    ? "—"
    : [Math.floor(s / 3600), Math.floor(s / 60) % 60, s % 60]
        .map((n) => String(n).padStart(2, "0"))
        .join(":");
const nectar: Record<string, string> = {
  Comforting: "#71baff",
  Motivating: "#b394ff",
  Satisfying: "#fc889e",
  Refreshing: "#5ddca6",
  Invigorating: "#ff8466",
};
const item = (k: string) => entries.get(canonical("item:" + k))?.name || k;
const pot = (name: string) =>
  name.endsWith(" Planter") || name.includes("Planter of Plenty")
    ? name
    : name + " Planter";
function Plot({ values, color }: { values: (string | null)[]; color: string }) {
  const id = useId();
  const known = values
    .filter((x): x is string => x !== null)
    .map((x) => BigInt(x));
  if (known.length < 2)
    return (
      <div className="plot empty">
        {t("Недостаточно данных", "Insufficient data")}
      </div>
    );
  const lo = known.reduce((a, b) => (a < b ? a : b)),
    hi = known.reduce((a, b) => (a > b ? a : b));
  const path = values
    .map((v, i) =>
      v === null
        ? ""
        : (i && values[i - 1] !== null ? "L" : "M") +
          (i * 360) / (values.length - 1) +
          "," +
          (hi === lo
            ? 50
            : 96 - Number(((BigInt(v) - lo) * 860n) / (hi - lo)) / 10),
    )
    .join(" ");
  return (
    <div className="plot" aria-hidden>
      <svg
        viewBox="0 0 360 100"
        preserveAspectRatio="none"
        width="100%"
        height="100%"
      >
        {known.length === values.length && (
          <>
            <defs>
              <linearGradient id={id} x2="0" y2="1">
                <stop stopColor={color} stopOpacity=".24" />
                <stop offset="1" stopColor={color} stopOpacity="0" />
              </linearGradient>
            </defs>
            <path d={path + " L360,100 L0,100 Z"} fill={"url(#" + id + ")"} />
          </>
        )}
        <path
          d={path}
          fill="none"
          stroke={color}
          strokeWidth="2"
          vectorEffect="non-scaling-stroke"
        />
      </svg>
    </div>
  );
}
type Props = { profile: Profile; u: User };
export function NativeCard({
  profile,
  u,
  list,
  index,
}: Props & { list: boolean; index: number }) {
  const { pid, name } = profile;
  const { row: r, message } = useNative(pid, !!profile.active && (!u.pilot_profiles || u.pilot_profiles.includes(pid)), "card");
  const s = r?.session,
    d = r?.overview?.items;
  return (
    <>
      <div className="line spread">
        <div className="line">
          <Avatar id={u.avatar} fallback={name} />
          <div>
            <h3 id={"account-name-" + pid}>{name}</h3>
            <span id={"account-state-" + pid} className="status off">
              {!profile.active
                ? t("Без места", "Unassigned")
                : r
                  ? (s?.ended != null
                      ? t("Сессия завершена", "Session ended")
                      : r.fresh
                        ? t("Снимок", "Snapshot")
                        : t("Архив", "Past snapshot")) +
                    (d?.field ? " · " + d.field : "")
                  : message || "—"}
            </span>
          </div>
        </div>
        <Icon id="next" />
      </div>
      <div className="line spread nums">
        <strong title={amount(r?.honey, numberLocale(u))}>
          {compact(r?.honey, u)}
        </strong>
        <span
          className={s?.honey_hour?.startsWith("-") ? "loss" : "rate"}
          title={t("Изменение баланса в час", "Net balance per hour")}
        >
          {s?.honey_hour ? (
            <>
              {!s.honey_hour.startsWith("-") && s.honey_hour !== "0" && (
                <Icon id="up" />
              )}{" "}
              {compact(s.honey_hour, u)}/{t("ч", "h")}
            </>
          ) : (
            "—"
          )}
        </span>
      </div>
      {!list && (
        <Plot
          values={r?.plot || []}
          color={
            ["#be9eff", "#76d7b1", "#ff949a", "#8ebcff", "#efc877"][index % 5]
          }
        />
      )}
      <div className="line meta" id={"account-readout-" + pid}>
        <Icon id="time" />
        {clock(s?.elapsed)}
        <span className="grow" />
        {d?.planters?.map((p, i) => (
          <Art key={i} id={"planter:" + pot(p.name)} size={24} />
        ))}
      </div>
    </>
  );
}
export function NativeOverview({
  profile,
  u,
  back,
}: { back: () => void } & Props) {
  const {
    row: r,
    message,
    busy,
    refresh,
  } = useNative(profile.pid, !!profile.active && !!u.telemetry_lab && (!u.pilot_profiles || u.pilot_profiles.includes(profile.pid)), "overview");
  const [selected, choose] = useState(""),
    [editing, edit] = useState(false),
    [error, fail] = useState("");
  const [graph,openGraph]=useState(false);
  const s = r?.session,
    d = { ...r?.overview?.items, ...r?.gear?.items },
    b = d?.blender,
    details = d?.amulets?.[selected];
  const locale = numberLocale(u),
    coverage = observedCoverage(s?.coverage, locale);
  const when = (at?: number) =>
    at == null
      ? "—"
      : new Date(at * 1000).toLocaleString(u.lang, {
          timeZone: u.tz,
          dateStyle: "short",
          timeStyle: "medium",
        });
  const time = when(r?.overview?.at),
    empty = <div className="absent">{t("Нет данных", "No data")}</div>;
  const update = d.shop?.[0]?.nextUpdate;
  const restock =
    update && d.shop?.every((a) => a.nextUpdate === update)
      ? when(update)
      : undefined;
  const stock = Object.entries(r?.stock?.items || {});
  if(graph) return <Graph pid={profile.pid} name={profile.name} u={u} back={()=>openGraph(false)}>
    {(d?.nectar || d?.planters) && <><small>{t("Последнее наблюдение","Latest observation")} · {time}</small>
    <div>{Object.entries(d.nectar||{}).map(([k,v])=><span key={k}><Art size={23} id={"nectar:"+k}/> {k} {clock(Number(v))}</span>)}</div>
    <div>{d.planters?.map((p,i)=><span key={i}><Art size={27} id={"planter:"+pot(p.name)}/> {pot(p.name)} · {p.field} {p.growth==null?"—":p.growth+"%"}</span>)}</div></>}
  </Graph>;
  return (
    <div className="w24">
      <div className="ov" data-live="native">
        <div className="line spread ov-return">
          <button className="bare back" onClick={back}>
            <Mark i="back" />
            {t("Аккаунты", "Accounts")}
          </button>
          <button className="bare open-graph" onClick={()=>openGraph(true)}><Mark i="rate"/>{t("График","Graph")}</button>
        </div>
        <div className="ov-head heading">
          <Avatar id={u.avatar} fallback={profile.name} size={52} />
          <div className="identity">
            <div>
              {editing ? (
                <form
                  onSubmit={async (e) => {
                    e.preventDefault();
                    const name = String(
                      new FormData(e.currentTarget).get("name"),
                    ).trim();
                    if (name)
                      try {
                        await api("profiles/edit", { pid: profile.pid, name });
                        location.reload();
                      } catch {
                        fail(t("Ошибка сохранения", "Save failed"));
                      }
                  }}
                >
                  <input
                    name="name"
                    aria-label={t("Имя профиля", "Profile name")}
                    defaultValue={profile.name}
                    maxLength={48}
                    autoFocus
                    onKeyDown={(e) => {
                      if (e.key === "Escape") edit(false);
                    }}
                  />
                  <button aria-label={t("Сохранить", "Save")}>
                    <Mark i="check" />
                  </button>
                </form>
              ) : (
                <>
                  <h1>{profile.name}</h1>
                  <button
                    aria-label={t("Изменить имя", "Rename")}
                    onClick={() => edit(true)}
                  >
                    <Mark i="edit" />
                  </button>
                </>
              )}
            </div>
            <div className="ov-meta" title={when(r?.at)}>
              <span>
                {s?.ended != null
                  ? t("Сессия завершена", "Session ended")
                  : t("Статус неизвестен", "Presence unknown")}
              </span>
              {d?.field && <time title={time}> · {d.field}</time>} ·{" "}
              {r?.fresh && r.at
                ? new Date(r.at * 1000).toLocaleTimeString(u.lang, {
                    timeZone: u.tz,
                  })
                : when(r?.at)}
            </div>
          </div>
          <div className="action">
            <span role="status">{error || message}</span>
            <button
              className="primary"
              aria-label={t("Обновить статистику", "Refresh")}
              disabled={busy || !profile.active || !u.telemetry_lab}
              onClick={refresh}
            >
              <Mark i="reload" />
              <span>{t("Обновить", "Refresh")}</span>
            </button>
          </div>
        </div>
        <div className="metrics metrics-strip">
          <div>
            <span className="metric-name">
              <Mark i="honey" />
              {t("Мёд", "Honey")}
            </span>
            <Exact value={r?.honey} u={u} />
          </div>
          <div>
            <span className="metric-name">
              <Mark i="rate" />
              {t("Баланс Δ/ч", "Balance Δ/h")}
            </span>
            <Exact value={s?.honey_hour} u={u} />
          </div>
          <div>
            <span className="metric-name">
              <Mark i="clock" />
              {t("Сессия", "Session")}
            </span>
            {clock(s?.elapsed)}
          </div>
          <div className="bag">
            <span>{t("Рюкзак", "Backpack")}</span>
            <Exact u={u} value={r?.pollen} /> /{" "}
            <Exact u={u} value={r?.capacity} />
            {r?.bag_percent != null && (
              <>
                {bar(Number(r.bag_percent), "var(--accent)")}
                {amount(r.bag_percent, locale)}%
              </>
            )}
            <span className="cov">
              Coverage <b>{"share" in coverage ? coverage.share : "—"}</b>
            </span>
          </div>
        </div>
        <Block
          title={t("События", "Events")}
          icon="logs"
          fold
          note={t("Δ за сессию", "Session net") + " · " + compact(s?.net, u)}
        >
          <div>
            {when(r?.at)}　{t("Наблюдение", "Observation")} ·{" "}
            <Exact u={u} value={s?.net} />
          </div>
          {s?.ended != null && (
            <div>
              {when(s.ended)}　{t("Сессия завершена", "Session ended")}
            </div>
          )}
        </Block>
        <div className="duo">
          <Block title={t("Амулеты", "Amulets")} icon="gem">
            <div className="medals" title={when(r?.gear?.at)}>
              {[
                "Star",
                "Moon",
                "Ant",
                "King Beetle",
                "Shell",
                "Stick Bug",
                "Cog",
              ].map((k) => {
                const a = d?.amulets?.[k];
                return a ? (
                  <button
                    key={k}
                    aria-label={a.name}
                    aria-expanded={selected === k}
                    onClick={() => choose(selected === k ? "" : k)}
                  >
                    <Art
                      id={
                        "amulet:" +
                        a.name +
                        (a.name.endsWith(" Amulet") ? "" : " Amulet")
                      }
                      size={44}
                    />
                  </button>
                ) : (
                  <span key={k} title={k}>
                    —
                  </span>
                );
              })}
            </div>
            {details && (
              <div className="mods">
                <b>{details.name}</b>
                {details.mods?.map((m, i) => (
                  <div key={i}>{m}</div>
                ))}
              </div>
            )}
          </Block>
          <Block
            title={t("Блендер", "Blender")}
            icon="mix"
            note={
              b?.remaining != null && r?.overview
                ? t("Финиш ≈ ", "ETA ≈ ") + when(r.overview.at + b.remaining)
                : b
                  ? time
                  : ""
            }
          >
            {!b ? (
              empty
            ) : (
              <div
                className="craft"
                title={
                  b.start == null
                    ? ""
                    : t("Старт, игровые секунды · ", "Start, game seconds · ") +
                      b.start
                }
              >
                <Art size={43} id={"item:" + item(b.name)} />
                <div>
                  <div className="pair">
                    <b>{item(b.name)}</b>
                    <span>
                      ≈ {b.estimate ?? "—"} / {b.count}
                    </span>
                  </div>
                  {b.estimate != null &&
                    bar((100 * b.estimate) / b.count, "#f2c56b")}
                  {t("Осталось ≈ ", "Remaining ≈ ")}
                  {b.estimate != null ? b.count - b.estimate : "—"} ·{" "}
                  <span title={time}>
                    {b.remaining === 0
                      ? t("По расчёту готово", "Estimated complete")
                      : clock(b.remaining)}
                  </span>
                </div>
              </div>
            )}
          </Block>
        </div>
        <Block
          title={t("Нектар", "Nectar")}
          icon="drop"
          note={d?.nectar ? "≈ " + time : ""}
        >
          <div className="rings">
            {Object.entries(nectar).map(([name, c]) => {
              const seconds = d?.nectar?.[name],
                p = seconds == null ? null : Math.round(seconds / 864);
              return (
                <div key={name}>
                  <div className="dial">
                    <svg viewBox="0 0 64 64" aria-hidden>
                      <circle cx="32" cy="32" r="28" />
                      {p != null && (
                        <circle
                          cx="32"
                          cy="32"
                          r="28"
                          pathLength="100"
                          stroke={c}
                          strokeDasharray={p + " 100"}
                        />
                      )}
                    </svg>
                    <Art id={"nectar:" + name} size={27} />
                  </div>
                  <div>
                    {name}
                    <strong>{clock(seconds)}</strong>
                    <b style={{ color: c }}>
                      {p == null ? "—" : "≈ " + p + "%"}
                    </b>
                  </div>
                </div>
              );
            })}
          </div>
        </Block>
        <Block
          title={t("Активные плантеры", "Active planters")}
          icon="plant"
          note={d?.planters ? time : ""}
        >
          {!d?.planters ? (
            empty
          ) : (
            <div className="pots">
              {d.planters.map((p, i) => (
                <div key={i}>
                  <Art size={48} id={"planter:" + pot(p.name)} />
                  <div>
                    <b>{pot(p.name)}</b>
                    <div className="field-name">{entries.has(canonical("field:" + p.field)) && <Art id={"field:" + p.field} size={16} />} {p.field}</div>
                    {p.growth != null &&
                      bar(p.growth, nectar[p.nectar || ""] || "var(--accent)")}
                    <div className="pair">
                      {p.nectar || "—"} ·{" "}
                      {p.growth == null ? "—" : p.growth + "%"}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Block>
        <div className="duo lower">
          <Block title="Guiding Star" icon="star">
            {d.guiding?.length === 5 ? (
              <div className="fields" title={when(r?.gear?.at)}>
                {d.guiding.map(({field, percent}) => (
                  <div key={field}>
                    {imageFor("field:" + field) && <Art id={"field:" + field} size={32} />}
                    <div className="guiding-name">{field}</div>
                    <strong>{percent}%</strong>
                  </div>
                ))}
              </div>
            ) : (
              <div className={d?.quests ? "fields unavailable" : "absent"}>
                {t("Вероятности недоступны", "Probabilities unavailable")}
              </div>
            )}
          </Block>
          <Block title={t("Счётчики квестов", "Quest counters")} icon="check">
            {!d?.quests ? (
              empty
            ) : (
              <div className="quests" title={when(r?.gear?.at)}>
                {Object.entries(d.quests).map(([name, n]) => (
                  <div key={name}>
                    <Art
                      size={36}
                      id={
                        (entries.has("npc:" + name.replace(/ 2$/, "")) ? "npc:" : "bee3d:") +
                        name.replace(/ 2$/, "")
                      }
                    />
                    <div>
                      {name}
                      <b>{n.toLocaleString(locale)}</b>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </Block>
        </div>
        <Block
          title={t("Магазин Dapper Bear", "Dapper Bear Shop")}
          icon="shop"
          note={
            restock
              ? t("Смена · ", "Refresh · ") + restock
              : d?.shop
                ? when(r?.gear?.at)
                : ""
          }
        >
          {!d?.shop ? (
            empty
          ) : (
            <div className="shop" title={when(r?.gear?.at)}>
              {d.shop.map((a, i) => (
                <div key={i}>
                  <Art id={"beequip:" + a.name} size={40} />
                  <b>{a.name}</b>
                  <span>
                    {a.quality != null && (
                      <>
                        <Mark i="star" />
                        {(a.quality / 2000).toLocaleString(locale, {
                          maximumFractionDigits: 2,
                        })}
                      </>
                    )}
                    {a.eligible != null && (
                      <small>
                        {a.eligible
                          ? t("Доступно", "Eligible")
                          : t("Недоступно", "Unavailable")}
                      </small>
                    )}
                    {a.requirements && (
                      <em>
                        {t("Условия", "Requirements")} ·{" "}
                        {a.requirements.join(", ")}
                      </em>
                    )}
                  </span>
                </div>
              ))}
            </div>
          )}
        </Block>
        <Block
          title={t("Инвентарь", "Inventory")}
          icon="box"
          note={when(r?.stock?.at)}
        >
          {!stock.length ? (
            empty
          ) : (
            <div className="stock">
              {stock.map(([k, n]) => {
                const change = r?.changes?.[k];
                const delta = change == null ? 0n : BigInt(change);
                return (
                  <div key={k}>
                    <Art id={"item:" + item(k)} size={34} />
                    <div>
                      <b>{item(k)}</b>
                      <Exact value={String(n)} u={u} />
                    </div>
                    {delta !== 0n && (
                      <b title={delta.toLocaleString(locale)} className={delta > 0 ? "gain" : "lost"}>
                        {delta > 0 ? "+" : ""}
                        {compact(String(delta), u)}
                      </b>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </Block>
      </div>
    </div>
  );
}
