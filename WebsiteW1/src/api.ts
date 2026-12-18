export type Appearance = {
  skin: "Native" | "Soft Glass" | "Graphite";
  theme: "system" | "light" | "dark";
  motion: boolean;
  numbers: "auto" | "ru-RU" | "en-US";
  hives: boolean;
  statistics: boolean;
  collections: boolean;
};
export type User = {
  telemetry_lab?: boolean;
  pilot_profiles?: string[];
  username: string;
  kkid: number;
  role: "owner" | "moderator" | "admin" | "user";
  email: string;
  telegram: string | null;
  display: string;
  avatar: string;
  badges: string[];
  lang: "ru" | "en";
  tz: string;
  bio: string;
  public: number;
  state: string;
  appearance: Appearance | null;
  profiles: {
    pid: string;
    name: string;
    active: number;
    roblox: string | null;
  }[];
  devices: {
    pid: string;
    did: string;
    seen: number;
    name: string;
    expires: number;
  }[];
  license: {
    slots: number;
    status: string;
    ends: number | null;
    features: string[];
  };
};
export const allowed = (u: User) =>
  ["owner", "moderator", "admin"].includes(u.role);
let csrf = "",
  cache: Promise<User | null> | undefined;
const controller = new AbortController();
window.addEventListener("pagehide", () => controller.abort());
window.addEventListener("pageshow", (e) => {
  if (e.persisted) location.reload();
});
type Reply = { csrf?: string; error?: string; pair_ticket?: string };
export async function api<T = Reply>(
  op: string,
  data: object = {},
  signal?: AbortSignal,
): Promise<T> {
  const url = op.startsWith("w2/") ? "/kk/v2/" + op.slice(3) : "/kk/v1/" + op;
  const res = await fetch(url, {
    cache: "no-store",
    mode: "same-origin",
    redirect: "error",
    signal: AbortSignal.any([controller.signal, AbortSignal.timeout(15000), ...(signal ? [signal] : [])]),
    ...(op === "csrf"
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-CSRF": csrf },
          body: JSON.stringify(data),
        }),
  });
  const result = (await res.json()) as Reply & T;
  if (!res.ok)
    throw Object.assign(new Error(result.error || "unavailable"), {
      status: res.status,
    });
  if (result.csrf) csrf = result.csrf;
  if (op !== "me" && op !== "stats") cache = undefined;
  return result;
}
export function current(force = false) {
  if (force) cache = undefined;
  return (cache ??= api<User>("me").catch((e) => {
    cache = undefined;
    if (e.status === 401) return null;
    throw e;
  }));
}
export const route = location.pathname.slice(1) || "home";
export const fragment = location.hash.slice(1);
if (route === "admin" && fragment)
  sessionStorage.setItem("kk-command", fragment);
if (route !== "home") history.replaceState(null, "", location.pathname);
export const code =
  route === "pair" && /^[A-Z2-7]{10}$/.test(fragment) ? fragment : "";
export let ticket: string | undefined;
export function setTicket(value?: string) {
  ticket = value;
}
