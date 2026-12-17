import { useEffect, useState } from "react";
import { api } from "./api";
type Pref = { rev: number; stats: boolean; history: boolean; inventory: boolean; diagnostics: boolean };
export type Page<T> = { rev: number; rows: T[]; next_cursor: number | null };
type Read<T> = { kind: "ok"; value: Page<T> } | { kind: "off" | "changed" };
export type Result<T> = Read<T> | { kind: "loading" | "error" | "denied" };
export const safeEpoch = (v: unknown): v is number => typeof v === "number" && Number.isSafeInteger(v) && v >= 0 && v <= 2 ** 40;

export async function readGrantedPage<T>(op: "range" | "sessions-list" | "reports" | "snapshots", pid: string, args: Record<string, unknown>, signal: AbortSignal, rev?: number): Promise<Read<T>> {
  const prefs = await api<Pref>("w2/preferences", { pid }, signal);
  if (!Number.isSafeInteger(prefs.rev) || prefs.rev < 0) throw Error("invalid_consent_revision");
  // Incident permissions are independent of statistics and history.
  const allowed = op === "reports" ? prefs.diagnostics === true :
    prefs.stats === true && prefs.history === true && (op !== "snapshots" || prefs.inventory === true);
  if (!allowed) return { kind: "off" };
  if (rev !== undefined && prefs.rev !== rev) return { kind: "changed" };
  const page = await api<Page<T>>("w2/" + op, { ...args, pid }, signal);
  if (!Array.isArray(page.rows) || page.rows.length > Number(args.limit) ||
      !(page.next_cursor === null || (Number.isSafeInteger(page.next_cursor) && page.next_cursor > Number(args.cursor))))
    throw Error("invalid_history_page");
  return prefs.rev === page.rev ? { kind: "ok", value: page } : { kind: "changed" };
}
export function usePage<T>(read: (signal: AbortSignal) => Promise<Read<T>>, refresh: number, watch: boolean) {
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
