import { useEffect, useRef, useState } from "react";
import { api, type User } from "./api";
import { t } from "./ui";
import { validCounter } from "./snapshot-values";
import { safeEpoch } from "./owner-page";
export type Profile = User["profiles"][number];
type Snapshot<T> = { at: number; expires: number; items: T };
type Native = {
  field?: string;
  nectar?: Record<string, number>;
  planters?: {
    name: string;
    field: string;
    growth?: number;
    nectar?: string;
  }[];
  quests?: Record<string, number>;
  amulets?: Record<string, { name: string; mods?: string[] }>;
  blender?: {
    name: string;
    count: number;
    start?: number;
    remaining?: number;
    estimate?: number;
  };
  shop?: {
    name: string;
    eligible?: boolean;
    quality?: number;
    nextUpdate?: number;
    requirements?: number[];
  }[];
};
type Row = {
  pid: string;
  sid: string;
  at: number;
  fresh?: boolean;
  honey: string | null;
  pollen: string | null;
  capacity: string | null;
  bag_percent?: string | null;
  session?: {
    sid: string;
    elapsed: number;
    net: string | null;
    honey_hour: string | null;
    coverage?: string;
    ended: number | null;
  };
  overview?: Snapshot<Native>;
  gear?: Snapshot<Native>;
  stock?: Snapshot<Record<string, string | number>>;
  changes?: Record<string, string | number>;
  plot?: (string | null)[];
};
type Data = { row?: Row; rev?: number; message: string };
type Pref = {
  rev: number;
  stats: boolean;
  bag: boolean;
  inventory: boolean;
  history: boolean;
};
export function useNative(
  pid: string,
  enabled: boolean,
  view: "overview" | "card",
) {
  const [data, set] = useState<Data>({ message: "" }),
    [attempt, refresh] = useState(0),
    [busy, lock] = useState(false);
  const cache = useRef<Data>({ message: "" });
  useEffect(() => {
    let request: AbortController | undefined,
      timer: ReturnType<typeof setTimeout>,
      disposed = false;
    function clear() {
      cache.current = { message: "" };
      set(cache.current);
    }
    async function read() {
      if (!enabled || disposed || document.hidden || request) return;
      const r = (request = new AbortController()),
        valid = () => !disposed && request === r && !r.signal.aborted;
      let repeat = true;
      lock(true);
      try {
        const prev = cache.current;
        const pref = () => api<Pref>("w2/preferences", { pid }, r.signal);
        const p = await pref();
        if (!valid()) return;
        if (
          !Number.isSafeInteger(p.rev) ||
          [p.stats, p.bag, p.inventory, p.history].some(
            (v) => typeof v !== "boolean",
          )
        )
          throw Error();
        if (!p.stats) {
          clear();
          set({ message: t("Статистика выключена", "Statistics off") });
          return;
        }
        const old = p.rev === prev.rev ? prev.row : undefined;
        const previous =
          p.inventory && p.history && old?.stock
            ? { ...old.stock, pid, sid: old.sid, rev: p.rev }
            : undefined;
        const page = await api<{ rows: Row[]; rev: number; next_cursor: null }>(
          "w2/latest",
          { pid, view, limit: 1, previous },
          r.signal,
        );
        if (!valid()) return;
        if (
          page.rev !== p.rev ||
          !Array.isArray(page.rows) ||
          page.rows.length > 1 ||
          page.next_cursor !== null
        )
          throw Error();
        const row = page.rows[0];
        if (row !== undefined) {
          if (
            !row ||
            row.pid !== pid ||
            !safeEpoch(row.at) ||
            !/^[a-f0-9]{32}$/.test(row.sid) ||
            (row.session && row.session.sid !== row.sid) ||
            (old && row.at < old.at)
          )
            throw Error();
          for (const n of [row.honey, row.pollen, row.capacity])
            if (
              n !== null &&
              (typeof n !== "string" || !/^(0|[1-9]\d{0,29})$/.test(n))
            )
              throw Error();
          if (
            row.plot &&
            (!Array.isArray(row.plot) ||
              row.plot.length > 38 ||
              row.plot.some(
                (v) =>
                  v !== null &&
                  (typeof v !== "string" || !/^(0|[1-9]\d{0,29})$/.test(v)),
              ))
          )
            throw Error();
          for (const snap of [row.overview, row.gear, row.stock]) {
            if (
              snap &&
              (!safeEpoch(snap.at) ||
                !safeEpoch(snap.expires) ||
                snap.at > row.at ||
                snap.expires <= snap.at ||
                !snap.items ||
                typeof snap.items !== "object")
            )
              throw Error();
          }
          if (row.stock && (Array.isArray(row.stock.items) || Object.keys(row.stock.items).length > 512 ||
              !Object.values(row.stock.items).every(validCounter))) throw Error();
          if (row.changes && Object.values(row.changes).some(v =>
              typeof v === "number" ? !Number.isSafeInteger(v) :
              typeof v !== "string" || !/^(0|-?[1-9][0-9]{0,29})$/.test(v))) throw Error();
          if (row.fresh !== undefined && typeof row.fresh !== "boolean")
            throw Error();
          if (!p.bag) {
            row.pollen = row.capacity = null;
            row.bag_percent = null;
          }
          if (!p.inventory || !p.history) {
            delete row.gear;
            delete row.stock;
            delete row.overview;
            delete row.changes;
          }
          if (
            old?.stock &&
            row.sid === old.sid &&
            row.stock?.at === old.stock.at
          )
            row.changes = old.changes;
        }
        const after = view === "card" ? p : await pref();
        if (!valid()) return;
        if (
          after.rev !== p.rev ||
          after.stats !== true ||
          after.inventory !== p.inventory ||
          after.bag !== p.bag ||
          after.history !== p.history
        )
          throw Error();
        const message = !row
          ? t("Нет наблюдений", "No observations")
          : !old
            ? ""
            : old.at === row.at && old.sid === row.sid
              ? t("Нет новых данных", "No new data")
              : t("Новый снимок", "New observation");
        cache.current = { rev: p.rev, row, message };
        set(cache.current);
      } catch (e) {
        if (!valid()) return;
        repeat = ![401, 403, 404].includes((e as { status: number }).status);
        clear();
        set({
          message: repeat
            ? t("Ошибка чтения", "Refresh failed")
            : t("Нет доступа", "Access denied"),
        });
      } finally {
        if (valid()) {
          lock(false);
          request = undefined;
          if (repeat) timer = setTimeout(read, view === "card" ? 90000 : 45000);
        }
      }
    }
    function stop() {
      clearTimeout(timer);
      request?.abort();
      request = undefined;
    }
    function visibility() {
      stop();
      clear();
      lock(false);
      if (!document.hidden) void read();
    }
    if (enabled) void read();
    else clear();
    document.addEventListener("visibilitychange", visibility);
    return () => {
      disposed = true;
      stop();
      document.removeEventListener("visibilitychange", visibility);
    };
  }, [pid, enabled, attempt, view]);
  return { ...data, busy, refresh: () => refresh((n) => n + 1) };
}
