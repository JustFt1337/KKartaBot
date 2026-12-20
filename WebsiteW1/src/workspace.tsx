import { Releases } from "./releases";
import { Menu, Navigation, titleOf, AccountLinks } from "./navigation";
import { Controls } from "./public";
import { Dashboard } from "./dashboard";
import { Reports } from "./reports";
import { useState, ReactNode } from "react";
import { allowed, api, User, route } from "./api";
import { Brand, t, Icon, Modal, Island } from "./ui";
import { Avatar, Settings } from "./settings";
import { Email, Flow } from "./auth";
function Administration({ u, flow }: { u: User; flow: Flow }) {
  return allowed(u) ? (
    <div className="admin">
      {u.role === "owner" && <Releases />}
      <Island create={flow.administration} />
    </div>
  ) : (
    <p>{t("Нет доступа", "Access denied")}</p>
  );
}
export function Workspace({
  u,
  flow,
  children,
  accountView,
}: {
  u: User | null;
  flow: Flow;
  children?: ReactNode;
  accountView?: 'dash' | 'overview';
}) {
  const [open, set] = useState(false),
    [error, fail] = useState("");
  const links: Record<string, string> = {
    account: "Dashboard",
    profiles: t("Профили", "Profiles"),
    devices: t("Устройства", "Devices"),
    license: t("Лицензия", "License"),
    security: t("Безопасность", "Security"),
    stats: t("Отчёты", "Reports"),
    settings: t("Настройки", "Settings"),
    ...(u && allowed(u) ? { admin: "Administration" } : {}),
  };
  const activePage = ["register", "login", "recover"].includes(route)
    ? "account"
    : route;
  const key = "kk.overview."+u?.kkid;
  const [selected, setSelected] = useState(() => {
    try { return u?.profiles.find(x=>x.pid===sessionStorage.getItem(key))?.pid || ""; }
    catch { return ""; }
  });
  function select(pid:string){
    setSelected(pid);
    try { if(pid) sessionStorage.setItem(key,pid); else sessionStorage.removeItem(key); } catch {}
  }
  const current = accountView ?? (
    activePage === "account"
      ? selected
        ? "overview"
        : "dash"
      : route === "home"
        ? location.hash.slice(1)
        : route);
  const title =
    titleOf(current) !== current
      ? titleOf(current)
      : links[current] ||
        (
          {
            pair: t("Вход в KARTA", "Sign in to KARTA"),
            activate: t("Активация", "Activation"),
          } as Record<string, string>
        )[route] ||
        "KK Account";
  return (
    <>
      <aside>
        <Brand />
        <Navigation current={current} />
        {u ? (
          <a className="foot" href="/settings">
            <Avatar id={u.avatar} size={36} />
            <b>{u.display}</b>
            <Icon id="next" />
          </a>
        ) : (
          <a className="foot" href="/login">
            {t("Войти", "Sign in")}
          </a>
        )}
      </aside>
      <article>
        <header>
          <Menu current={current} />
          <div className="mobile">
            <Brand />
          </div>
          <div className="desktop">Workspace　 /　 {title}</div>
          <span className="grow" />
          {u ? (
            <>
              <button
                className="bare account-menu"
                aria-label="KK Account"
                onClick={() => set(true)}
              >
                <span className="desktop">KK Account</span>
                <span className="mobile">
                  <Icon id="settings" />
                </span>
              </button>
              {open && (
                <Modal title="KK Account" close={() => set(false)}>
                  <div className="line"><Avatar id={u.avatar} /><h2>{u.display}</h2></div>
                  <a href="/settings">KK Account</a>
                  <AccountLinks u={u} />

                  <button
                    className="bare"
                    onClick={async () => {
                      try {
                        await api("logout");
                        location.replace("/login");
                      } catch (e) {
                        fail(flow.errorText(e));
                      }
                    }}
                  >
                    {t("Выйти", "Sign out")}
                  </button>
                </Modal>
              )}
            </>
          ) : (
            <small>{t("Демо", "Demo")}</small>
          )}
          <Controls u={u} />
        </header>
        <main>
          {error && <p role="alert">{error}</p>}
          {children ||
            (u && (
              <>
                {activePage !== "account" && (
                  <div className="line spread heading">
                    <h1>{title}</h1>
                  </div>
                )}
                {activePage === "account" ? (
                  <Dashboard u={u} selected={selected} select={select} />
                ) : route === "settings" ? (
                  <Settings u={u} flow={flow} />
                ) : route === "stats" ? (
                  <Reports u={u} flow={flow} />
                ) : route === "admin" ? (
                  <Administration u={u} flow={flow} />
                ) : (
                  <>
                    {route === "security" && <Email flow={flow} />}
                    <Island create={flow.panel} />
                  </>
                )}
              </>
            ))}
        </main>
      </article>
    </>
  );
}
