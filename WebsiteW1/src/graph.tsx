import { useEffect, useRef, useState } from "react";
import { api, type User } from "./api";
import { t } from "./ui";
import "./graph.css";

type Sample = [
  number,
  string | null,
  string | null,
  string | null,
  boolean,
  string?,
  Record<string, number>?,
];
type History = {
  points: Sample[];
  events: [number, string, number][];
  coverage: number | null;
  phases?: Record<string, number>;
  icons?: Record<string, string>;
};
const colors = ["#9ee080", "#efc071", "#c9aaff", "#63cdbd"];
export function Graph({
  pid,
  name,
  u,
  back,
  children,
}: {
  pid: string;
  name: string;
  u: User;
  back: () => void;
  children: React.ReactNode;
}) {
  const [hours, period] = useState(1),
    [auto, toggle] = useState(true),
    [version, reload] = useState(0);
  const [data, set] = useState<History>(),
    [error, fail] = useState(false),
    [busy, loading] = useState(false);
  const [zoom, scale] = useState(1),
    [pos, move] = useState(1),
    [visible, show] = useState([true, false, true, true]);
  const drag = useRef<number | undefined>(undefined);
  const canvas = useRef<HTMLCanvasElement>(null);
  const labels = [
    t("Баланс Δ/с", "Balance Δ/s"),
    t("Баланс Δ/ч", "Balance Δ/h"),
    t("Изменение баланса", "Balance change"),
    t("Рюкзак", "Backpack") + " %",
  ];
  const phaseNames: Record<string, string> = {
    gather: t("Сбор", "Gather"),
    convert: t("Конвертация", "Convert"),
    other: t("Другое", "Other"),
    unknown: t("Неизвестно", "Unknown"),
  };
  const phaseColors: Record<string, string> = {
    gather: "#a6ff7c",
    convert: "#feca40",
    other: "#859aad",
    unknown: "#918995",
  };
  const [buffs, setBuffs] = useState(true);
  const types: Record<string, string> = {
    reported: t("Получено сообщение об отключении", "Disconnect reported"),
    disconnect: t("Отключение", "Disconnect"),
    reconnect: t("Переподключение", "Reconnect"),
    server_hop: t("Смена сервера", "Server hop"),
    manual_stop: t("Остановлено", "Manual stop"),
    teleport: t("Телепорт", "Teleport"),
    unknown_gap: t("Нет измерений", "Unknown gap"),
  };
  const date = new Intl.DateTimeFormat(u.lang, {
    timeZone: u.tz,
    day: "2-digit",
    month: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hourCycle: "h23",
  });
  const stamp = (n: number) => date.format(n * 1000);
  useEffect(() => {
    const c = new AbortController();
    let timer: number;
    let icons: Record<string, string> = {};
    let cache: Record<string, Sample[]> = {};
    async function fetchHistory() {
      if (!document.hidden) {
        loading(true);
        try {
          const h = await api<
            History & { manifest?: string[]; chunks?: Record<string, Sample[]> }
          >("w2/graph", { pid, hours, known: Object.keys(cache) }, c.signal);
          if (h.manifest && h.chunks) {
            const next: Record<string, Sample[]> = {};
            for (const key of h.manifest) {
              const points = h.chunks[key] ?? cache[key];
              if (!Array.isArray(points)) throw Error("incomplete_history");
              next[key] = points;
            }
            h.points = h.manifest.flatMap((key) => next[key]);
            cache = next;
          }
          if (!c.signal.aborted) {
            icons = h.icons ?? icons;
            h.icons = icons;
            set(h);
            fail(false);
          }
        } catch {
          if (!c.signal.aborted) {
            cache = {};
            fail(true);
            set(undefined);
          }
        } finally {
          if (!c.signal.aborted) loading(false);
        }
      }
      if (auto && !c.signal.aborted)
        timer = window.setTimeout(fetchHistory, 60000);
    }
    fetchHistory();
    return () => {
      c.abort();
      clearTimeout(timer);
    };
  }, [hours, pid, auto, version]);
  useEffect(() => {
    const el = canvas.current;
    if (!el || !data || data.points.length < 2) return;
    const ctx = el.getContext("2d")!,
      points = data.points,
      first = points[0][0],
      last = points.at(-1)![0];
    const span = Math.max(1, (last - first) / zoom),
      start = first + (last - first - span) * pos;
    const base = points.find((p) => p[1] != null)?.[1];
    const rows = points
      .filter((p) => p[0] >= start && p[0] <= start + span)
      .map(([time, h, r, b, gap, phase, levels]) => ({
        phase,
        levels,
        time,
        h,
        gap,
        v: [
          r === null ? null : +r,
          r === null ? null : +r * 3600,
          h === null || base == null ? null : Number(BigInt(h) - BigInt(base)),
          b === null ? null : +b,
        ],
      }));
    const fmt = new Intl.NumberFormat(u.lang, {
      notation: "compact",
      maximumFractionDigits: 2,
    });
    const channels = visible.flatMap((on, i) => (on ? [i] : []));
    const names = buffs
      ? Array.from(
          new Set(rows.flatMap((r) => Object.keys(r.levels ?? {}))),
        ).sort()
      : [];
    const images: Record<string, HTMLImageElement> = {};
    let w = 0,
      h = 0;
    const x = (time: number) => 58 + ((w - 72) * (time - start)) / span;
    function paint(cursor?: number) {
      if (!el) return;
      w = el.clientWidth;
      h = channels.length * 161 + 46 + names.length * 38;
      el.width = w * 2;
      el.height = h * 2;
      ctx.scale(2, 2);
      ctx.fillStyle = "#191820";
      ctx.fillRect(0, 0, w, h);
      ctx.font = "12px Inter, sans-serif";
      const cursorTime =
        cursor == null ? null : start + ((cursor - 58) * span) / (w - 72);
      const near =
        cursorTime == null
          ? undefined
          : rows.reduce<(typeof rows)[number] | undefined>(
              (a, p) =>
                Math.abs(p.time - cursorTime) <=
                  Math.min(30, (span * 18) / (w - 72)) &&
                (!a ||
                  Math.abs(p.time - cursorTime) < Math.abs(a.time - cursorTime))
                  ? p
                  : a,
              undefined,
            );
      const count = w < 500 ? 3 : 6;
      for (let i = 0; i <= count; i++) {
        const time = start + (span * i) / count,
          xx = x(time);
        ctx.fillStyle = "#302e3b";
        ctx.fillRect(xx, 32, 1, h - 72);
        ctx.fillStyle = "#bbb7c9";
        ctx.textAlign = i === count ? "right" : i ? "center" : "left";
        const text = stamp(time);
        ctx.fillText(
          span > 86400
            ? text.slice(0, 5) + " " + text.slice(-8, -3)
            : text.slice(-8),
          xx,
          h - 17,
        );
      }
      ctx.textAlign = "left";
      for (const [a, kind, b] of data!.events) {
        if (a > start + span || b < start) continue;
        const left = Math.max(58, x(a));
        ctx.fillStyle =
          kind === "unknown_gap"
            ? "#ec9b8430"
            : kind === "reconnect"
              ? "#76dabf"
              : "#ff998c";
        ctx.fillRect(left, 32, Math.max(1, x(b) - left), h - 72);
      }
      for (const [i, row] of rows.entries()) {
        const next = rows[i + 1];
        if (row.phase && next && !next.gap) {
          ctx.fillStyle = phaseColors[row.phase];
          ctx.fillRect(x(row.time), 32, x(next.time) - x(row.time), 4);
        }
      }
      names.forEach((name, i) => {
        const top = channels.length * 161 + 38 * i;
        ctx.fillStyle = "#d1c5f8";
        ctx.font = "12px Inter,sans-serif";
        const icon = images[name];
        if (icon?.naturalWidth) ctx.drawImage(icon, 12, top + 3, 28, 28);
        const level = near?.levels?.[name];
        ctx.fillText(
          name[0].toUpperCase() +
            name.slice(1) +
            (near ? "   ×" + (level ?? "—") : ""),
          58,
          top + 14,
        );
        const max = rows.reduce(
          (m, r) => Math.max(m, r.levels?.[name] ?? 0),
          1,
        );
        for (const [index, row] of rows.entries()) {
          const value = row.levels?.[name];
          if (value == null) continue;
          const next = rows[index + 1];
          const width =
            next && !next.gap
              ? x(Math.min(row.time + 6, next.time)) - x(row.time)
              : 1;
          ctx.fillStyle = "#b49bfa";
          ctx.fillRect(
            x(row.time),
            top + 34,
            Math.max(1, width),
            -Math.max(1, (16 * value) / max),
          );
        }
      });
      channels.forEach((id, j) => {
        const y = 161 * j + 42;
        let min = 0,
          max = id === 3 ? 100 : 0;
        for (const row of rows) {
          const v = row.v[id];
          if (v != null) {
            min = Math.min(min, v);
            max = Math.max(max, v);
          }
        }
        const py = (v: number) =>
          y + 107 - (107 * (v - min)) / (max - min || 1);
        ctx.fillStyle = colors[id];
        ctx.font = "600 13px Inter,sans-serif";
        ctx.fillText(labels[id], 14, y - 20);
        ctx.font = "11px Inter,sans-serif";
        if (near) {
          const v = near.v[id];
          ctx.textAlign = "right";
          ctx.fillText(v == null ? "—" : fmt.format(v), w - 14, y - 20);
          ctx.textAlign = "left";
        }
        if (!rows.some((p) => p.v[id] != null)) {
          ctx.fillStyle = "#bcb8c9";
          ctx.fillText(t("Нет измерений", "No samples"), 72, y + 55);
          return;
        }
        for (const v of max === min ? [min] : [min, (min + max) / 2, max]) {
          ctx.fillStyle = "#bcb8c9";
          ctx.fillText(fmt.format(v), 6, py(v) + 4, 49);
          ctx.fillStyle = "#393643";
          ctx.fillRect(58, py(v), w - 72, 1);
        }
        ctx.strokeStyle = colors[id];
        ctx.lineWidth = 1.6;
        ctx.beginPath();
        let connected = false;
        for (const row of rows) {
          const v = row.v[id];
          if (v == null) {
            connected = false;
            continue;
          }
          const xx = x(row.time),
            yy = py(v);
          if (!connected || row.gap) ctx.moveTo(xx, yy);
          else ctx.lineTo(xx, yy);
          connected = true;
        }
        ctx.stroke();
      });
      if (
        cursorTime != null &&
        cursor != null &&
        cursor >= 58 &&
        cursor <= w - 14
      ) {
        ctx.fillStyle = "#ebe0ff";
        ctx.fillRect(cursor, 32, 1, h - 72);
        ctx.fillStyle = "#191820";
        ctx.fillRect(0, h - 37, w, 37);
        ctx.fillStyle = "#ebe0ff";
        ctx.fillText(
          stamp(near?.time ?? cursorTime) + "  ·  " + (near?.h ?? "—"),
          12,
          h - 16,
          w - 24,
        );
      }
    }
    for (const name of names) {
      const src = data.icons?.[name];
      if (!src?.startsWith("data:image/png;base64,")) continue;
      const img = (images[name] = new Image());
      img.onload = () => paint();
      img.src = src;
    }
    const obs = new ResizeObserver(() => paint());
    obs.observe(el);
    el.onpointerdown = (e) => {
      drag.current = e.clientX;
      el.setPointerCapture(e.pointerId);
    };
    el.onpointerup = el.onpointercancel = () => {
      drag.current = undefined;
    };
    el.onpointermove = (e) => {
      if (drag.current != null && zoom > 1) {
        const dx = e.clientX - drag.current;
        drag.current = e.clientX;
        move((p) => Math.max(0, Math.min(1, p - dx / (w - 72) / (zoom - 1))));
      } else paint(e.offsetX);
    };
    el.onpointerleave = () => paint();
    return () => {
      obs.disconnect();
      for (const img of Object.values(images)) img.onload = null;
      el.onpointermove =
        el.onpointerdown =
        el.onpointerleave =
        el.onpointerup =
        el.onpointercancel =
          null;
    };
  }, [data, visible, zoom, pos, u.lang, u.tz, buffs]);
  return (
    <section className="kkgraph">
      <div>
        <button onClick={back}>← {name}</button>
        <strong>{t("График", "Graph")}</strong>
        <button disabled={busy} onClick={() => reload((v) => v + 1)}>
          ↻ {t("Обновить", "Refresh")}
        </button>
        <label>
          <input
            type="checkbox"
            checked={auto}
            onChange={() => toggle(!auto)}
          />
          {t("Авто", "Auto")}
        </label>
        <button
          disabled={!data || data.points.length < 2}
          onClick={() => {
            const a = document.createElement("a");
            a.href = canvas.current!.toDataURL();
            a.download = "KARTA.png";
            a.click();
          }}
        >
          ↓ PNG
        </button>
      </div>
      <div>
        {[1, 3, 6, 12, 24, 48, 0].map((n) => (
          <button
            key={n}
            aria-pressed={hours === n}
            onClick={() => {
              if (n !== hours) {
                set(undefined);
                period(n);
                scale(1);
                move(1);
              }
            }}
          >
            {n ? n + t(" ч", " h") : t("Сессия", "Session")}
          </button>
        ))}
      </div>
      {error ? (
        <p>
          {t(
            "Проверьте доступ и разрешение на историю",
            "Check access and history consent",
          )}
        </p>
      ) : !data ? (
        <p>…</p>
      ) : data.points.length < 2 ? (
        <p>{t("Недостаточно измерений", "Insufficient observations")}</p>
      ) : (
        <>
          <div>
            {labels.map((l, i) => (
              <button
                key={i}
                style={{ color: visible[i] ? colors[i] : undefined }}
                onClick={() =>
                  show(
                    visible.map((x, j) =>
                      j === i ? !x || visible.filter(Boolean).length === 1 : x,
                    ),
                  )
                }
              >
                {visible[i] ? "✓ " : ""}
                {l}
              </button>
            ))}
          </div>
          <div>
            <small>
              {stamp(data.points[0][0])} – {stamp(data.points.at(-1)![0])}
            </small>
            <small>
              Coverage ·{" "}
              {data.coverage == null
                ? "—"
                : (100 * data.coverage).toFixed(1) + "%"}
            </small>
          </div>
          <div>
            {Object.entries(data.phases ?? {}).map(([name, value]) => (
              <small key={name} style={{ color: phaseColors[name] }}>
                {phaseNames[name]} · {Math.floor(value / 60)} {t("мин", "min")}{" "}
                {value % 60} {t("с", "s")}
              </small>
            ))}
            {data.points.some((p) => p[6]) && (
              <button aria-pressed={buffs} onClick={() => setBuffs(!buffs)}>
                {t("Уровни баффов", "Buff levels")}
              </button>
            )}
          </div>
          <canvas
            ref={canvas}
            aria-label={t(
              "История баланса и рюкзака",
              "Balance and backpack history",
            )}
          />
          <div>
            <button onClick={() => scale(Math.max(1, zoom / 2))}>−</button>
            {zoom}×
            <button onClick={() => scale(Math.min(64, zoom * 2))}>+</button>
            <input
              aria-label={t("Время", "Time")}
              type="range"
              min="0"
              max="1"
              step=".001"
              value={pos}
              disabled={zoom === 1}
              onChange={(e) => move(+e.target.value)}
            />
          </div>
          {data.events.length > 0 && (
            <section className="marks">
              {data.events.map(([a, k, b], i) => (
                <span key={i}>
                  {stamp(a)} {types[k]} {a !== b ? "→ " + stamp(b) : ""}
                </span>
              ))}
            </section>
          )}
        </>
      )}
      {children}
    </section>
  );
}
