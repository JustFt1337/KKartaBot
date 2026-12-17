import { Reports } from "./reports";
import { useState, ReactNode } from "react";
import { allowed, api, User, route } from "./api";
import { Brand, t, Icon, Modal, Island } from "./ui";
import { Avatar, Settings } from "./settings";
import { Email, Flow } from "./auth";
function Dashboard({ u }: { u: User }) {
  const l = u.license;
  const [selected, select] = useState("");
  return (
    <>
      <section>
        <div className="line wrap">
          <Avatar id={u.avatar} />
          <h2>{u.display}</h2>
          <small>
            @{u.username} · KK {u.kkid}
          </small>
          {u.badges.map((b) => (
            <small key={b}>{b}</small>
          ))}
        </div>
        <div className="line spread">
          <a href="/license">
            {t("Лицензия", "License")} ·{" "}
            {t(
              (
                {
                  active: "активна",
                  expired: "истекла",
                  revoked: "отозвана",
                  none: "нет",
                } as Record<string, string>
              )[l.status] || l.status,
              l.status,
            )}
          </a>
          <b>
            {u.profiles.filter((p) => p.active).length} / {l.slots}
          </b>
          <a
            className="primary"
            href={l.status === "active" ? "/pair" : "/activate"}
          >
            {l.status === "active"
              ? t("Подключить устройство", "Connect device")
              : t("Активировать ключ", "Activate key")}
          </a>
        </div>
      </section>
      <div className="line spread heading">
        <h2>{t("Игровые профили", "Game profiles")}</h2>
        <a href="/profiles">
          {t("Управление", "Manage")}
          <Icon id="next" />
        </a>
      </div>
      {!u.profiles.length && (
        <section>
          <p>
            {t(
              "Профилей пока нет. Создайте профиль для подключения клиента.",
              "Create your first profile to connect the client.",
            )}
          </p>
          <a href="/profiles">{t("Создать профиль", "Create profile")}</a>
        </section>
      )}
      {u.profiles.length > 1 && (
        <div className="tabs">
          <button className={!selected ? "on" : ""} onClick={() => select("")}>
            {t("Все", "All")}
          </button>
          {u.profiles.map((x) => (
            <button
              key={x.pid}
              className={x.pid === selected ? "on" : ""}
              onClick={() => select(x.pid)}
            >
              {x.name}
            </button>
          ))}
        </div>
      )}
      {u.profiles
        .filter((x) => !selected || x.pid === selected)
        .map((p) => {
          const devices = u.devices.filter(
            (d) => d.pid === p.pid && d.expires > Date.now() / 1000,
          );
          return (
            <section key={p.pid}>
              <div className="line spread">
                <h2>{p.name}</h2>
                <small>
                  {p.active
                    ? t("Назначено место", "Assigned")
                    : t("Нет места", "Unassigned")}
                </small>
              </div>
              {devices.map((d) => (
                <a key={d.did} href="/devices">
                  {d.name} · {t("Последняя связь", "Last seen")}{" "}
                  {new Date(d.seen * 1000).toLocaleString(u.lang, {
                    timeZone: u.tz,
                  })}
                </a>
              ))}
              {!devices.length && (
                <p>{t("Нет подключённых устройств", "No paired devices")}</p>
              )}
              <p>
                {t(
                  "История игровой сессии пока недоступна.",
                  "Session history is not available yet.",
                )}
              </p>
            </section>
          );
        })}
    </>
  );
}
function Administration({ u, flow }: { u: User; flow: Flow }) {
  return allowed(u) ? (
    <div className="admin">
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
}: {
  u: User | null;
  flow: Flow;
  children?: ReactNode;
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
  const title =
    links[activePage] ||
    (
      { pair: "Device Code", activate: t("Активация", "Activation") } as Record<
        string,
        string
      >
    )[route] ||
    "Game Tools";
  const nav = (
    <>
      <Brand />
      {Object.entries(links).map(([id, label], i) => (
        <a
          key={id}
          href={"/" + id}
          className={id === activePage ? "active" : ""}
        >
          <Icon
            id={
              [
                "dash",
                "table",
                "plus",
                "star",
                "tune",
                "rank",
                "settings",
                "time",
              ][i]
            }
          />
          {label}
        </a>
      ))}
      {u && (
        <a href="/#member" onClick={() => set(false)}>
          <Icon id="settings" />
          {t("Участники", "Members")}
        </a>
      )}
      <small>Game Tools</small>
      {["builder", "advisor", "recipe", "bond", "rank"].map((k, i) => (
        <a key={k} href={"/#" + k} onClick={() => set(false)}>
          <Icon id={k} />
          {
            ["Hive Builder", "Hive Advisor", "Recipe", "Bond", "Leaderboards"][
              i
            ]
          }
        </a>
      ))}
      {u && (
        <a className="foot" href="/settings">
          <Avatar id={u.avatar} />
          <b>{u.display}</b>
        </a>
      )}
    </>
  );
  return (
    <>
      <aside>{nav}</aside>
      <article>
        <header>
          <button
            aria-label="Menu"
            className="bare mobile"
            onClick={() => set(true)}
          >
            <Icon id="menu" />
          </button>
          <div className="mobile">
            <Brand />
          </div>
          <div className="desktop">Workspace　 /　 {title}</div>
          <span className="grow" />
          {u ? (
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
          ) : (
            <a href="/login">{t("Войти", "Sign in")}</a>
          )}
        </header>
        {open && (
          <Modal title="Menu" close={() => set(false)}>
            {nav}
          </Modal>
        )}
        <main>
          {error && <p role="alert">{error}</p>}
          {children ||
            (u && (
              <>
                <h1 className="heading">{title}</h1>
                {activePage === "account" ? (
                  <Dashboard u={u} />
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
