import { useState } from "react";
import { User } from "./api";
import { NativeOverview, NativeCard } from "./native-overview";
import { SessionHistory } from "./session-history";
import { LabPrivacy } from "./lab-privacy";
import { IncidentHistory } from "./incident-history";
import { SnapshotNotebook } from "./snapshot-notebook";

import { Icon, Picker, Tabs, t } from "./ui";
import { stockNames } from "../generated/rules";
import { itemKey } from "./assets";
import { Picture } from "./picture";
import "./live-overview.css";
export function Dashboard({
  u,
  selected,
  select,
  renderCard,
}: {
  u: User;
  selected: string;
  select: (pid: string) => void;
  renderCard?: (
    profile: User["profiles"][number],
    list: boolean,
  ) => React.ReactNode;
}) {
  const [list, mode] = useState(false),
    [filter, set] = useState(0),
    [incidentOpen, setIncidentOpen] = useState(false),
    [tab, show] = useState(0),
    [more, expand] = useState(false),
    [dataEpoch, refreshData] = useState(0);
  const profiles = u.profiles,
    assigned = profiles.filter((x) => x.active).length;
  const options = [
    t("Все аккаунты", "All accounts") + " · " + profiles.length,
    t("С местом", "Assigned") + " · " + assigned,
    t("Без места", "Unassigned") + " · " + (profiles.length - assigned),
  ];
  const profile = profiles.find((x) => x.pid === selected),
    missing = t("Нет данных сессии", "No session data");
  const change = (id: string) => {
    setIncidentOpen(false);
    expand(false);
    show(0);
    select(id);
    window.scrollTo(0, 0);
  };
  const devices = u.devices.filter(
    (d) => d.pid === selected && d.expires > Date.now() / 1000,
  );
  if (profile)
    return (
      <>
        <NativeOverview
          key={[u.kkid, profile.pid, dataEpoch].join(":")}
          u={u}
          profile={profile}
          back={() => change("")}
        />
        <details onToggle={(e) => expand(e.currentTarget.open)} open={more}>
          <summary>
            {t("Управление и история", "Manage and view history")}
          </summary>
          {more && (
            <>
              <a href="/stats">
                {t("Разрешения и отчёты", "Permissions and reports")} →
              </a>
              <Picker
                title={t("Аккаунт", "Account")}
                value={profile.name}
                options={profiles.map((x) => x.name)}
                change={(_, i) => change(profiles[i].pid)}
              />
              <Tabs
                labels={[
                  t("Обзор", "Overview"),
                  t("Инвентарь", "Inventory"),
                  t("Прогресс", "Progress"),
                ]}
                groupLabel={t("Раздел профиля", "Profile section")}
                index={tab}
                change={show}
              />
              {tab === 1 && u.telemetry_lab && profile.active ? (
                <SnapshotNotebook
                  key={[u.kkid, profile.pid, dataEpoch].join(":")}
                  u={u}
                  pid={profile.pid}
                />
              ) : (
                tab === 1 && (
                  <section>
                    <h2>{t("Изменения инвентаря", "Inventory changes")}</h2>
                    {stockNames.slice(3).map((x, i) => (
                      <div className="line row" key={x}>
                        <Picture id={itemKey(i + 3)} />
                        {x}
                        <span className="grow" />—
                      </div>
                    ))}
                  </section>
                )
              )}
              {tab === 2 && (
                <section>
                  <h2>{t("Амулеты", "Amulets")}</h2>
                  <p>{missing}</p>
                  <div className="line wrap">
                    {[
                      "King Beetle",
                      "Moon",
                      "Supreme Ant",
                      "Supreme Shell",
                      "Diamond Stick Bug",
                      "Supreme Cog",
                      "Supreme Star",
                    ].map((x) => (
                      <Picture
                        key={x}
                        id={"amulet:" + x + " Amulet"}
                        size={42}
                      />
                    ))}
                  </div>
                  {[
                    [itemKey(14), "Blender"],
                    ["npc:Polar Bear", "Polar Bear"],
                    ["beequip:Thimble", "Beequips"],
                    ["field:Clover Field", "Guiding Star"],
                  ].map(([key, title]) => (
                    <div key={key} className="line">
                      <Picture id={key} size={32} />
                      <p>{title} · —</p>
                    </div>
                  ))}
                  <a href="/#builder">Hive Builder →</a>
                </section>
              )}
              {tab === 0 && u.telemetry_lab && profile.active && (
                <div key={[u.kkid, profile.pid, dataEpoch].join(":")}>
                  <SessionHistory u={u} pid={profile.pid} />
                  <details
                    onToggle={(e) => setIncidentOpen(e.currentTarget.open)}
                  >
                    <summary>
                      {t("Диагностика подключения", "Connection diagnostics")}
                    </summary>
                    {incidentOpen && (
                      <IncidentHistory u={u} pid={profile.pid} />
                    )}
                  </details>
                </div>
              )}
              {u.telemetry_lab && (
                <LabPrivacy
                  key={u.kkid + ":" + profile.pid}
                  scope={profile}
                  invalidate={() => refreshData((n) => n + 1)}
                />
              )}
              <section>
                <h2>{t("Устройства", "Devices")}</h2>
                {devices.map((d) => (
                  <p key={d.did}>
                    {d.name} · {t("Последняя связь", "Last seen")}{" "}
                    {new Date(d.seen * 1000).toLocaleString(u.lang, {
                      timeZone: u.tz,
                    })}
                  </p>
                ))}
                {!devices.length && (
                  <p>{t("Нет подключённых устройств", "No paired devices")}</p>
                )}
                <a href="/devices">{t("Управление", "Manage")}</a>
              </section>
            </>
          )}
        </details>
      </>
    );
  const visible = profiles.filter(
    (x) => !filter || !!x.active === (filter === 1),
  );
  return (
    <>
      <div className="line spread heading">
        <h1>{t("Игровые аккаунты", "Game accounts")}</h1>
        <a
          className="primary"
          href={
            u.license.status !== "active"
              ? "/activate"
              : profiles.length
                ? "/pair"
                : "/profiles"
          }
        >
          <Icon id="plus" />
          {t("Подключить", "Connect")}
        </a>
      </div>
      <div className="line spread toolbar">
        <Picker
          title={t("Аккаунты", "Accounts")}
          value={options[filter]}
          options={options}
          change={(_, i) => set(i)}
        />
        <div className="line">
          {["Grid", "Table"].map((x, i) => (
            <button
              key={x}
              className={list === !!i ? "on" : "bare"}
              aria-pressed={list === !!i}
              aria-label={i ? t("Таблица", "Table") : t("Сетка", "Grid")}
              onClick={() => mode(!!i)}
            >
              <Icon id={i ? "table" : "dash"} />
            </button>
          ))}
        </div>
      </div>
      <div className={list ? "rows" : "grid"}>
        {visible.map((x) => (
          <button
            className="account"
            key={x.pid}
            onClick={() => change(x.pid)}
            aria-labelledby={"account-name-" + x.pid}
            aria-describedby={[
              "account-state-" + x.pid,
              ...(u.telemetry_lab || !list ? ["account-readout-" + x.pid] : []),
            ].join(" ")}
          >
            {renderCard?.(x, list) ??
              (u.telemetry_lab ? (
                <NativeCard
                  key={u.kkid + ":" + x.pid}
                  u={u}
                  profile={x}
                  list={list}
                  index={profiles.indexOf(x)}
                />
              ) : (
                <>
                  <div className="line spread">
                    <div className="line">
                      <span
                        className="avatar monogram"
                        style={{ width: 44, height: 44 }}
                      >
                        {Array.from(x.name).slice(0, 2).join("").toUpperCase()}
                      </span>
                      <div>
                        <h3 id={"account-name-" + x.pid}>{x.name}</h3>
                        <span
                          id={"account-state-" + x.pid}
                          className={"status " + (x.active ? "" : "off")}
                        >
                          {x.active
                            ? t("Место назначено", "Assigned")
                            : t("Без места", "Unassigned")}
                        </span>
                      </div>
                    </div>
                    <Icon id="next" />
                  </div>
                  <div className="line spread nums">
                    <strong>—</strong>
                    <span className="rate">
                      <Icon id="up" /> —/{t("ч", "h")}
                    </span>
                  </div>
                  {!list && (
                    <div id={"account-readout-" + x.pid} className="plot empty">
                      {missing}
                    </div>
                  )}
                  <div className="line meta">
                    <Icon id="time" />—<span className="grow" />
                    <span className="planter-state">
                      {t("Плантеры", "Planters")} · —
                    </span>
                  </div>
                </>
              ))}
          </button>
        ))}
      </div>

      {!visible.length && (
        <section>
          <p>
            {profiles.length
              ? t("Нет совпадений", "No matches")
              : t(
                  "Создайте игровой профиль для подключения клиента.",
                  "Create a game profile to connect the client.",
                )}
          </p>
        </section>
      )}
      <div className="line spread">
        <a href="/profiles">
          {t("Управление профилями", "Manage profiles")} <Icon id="next" />
        </a>
        <a href="/license">
          {t("Лицензия", "License")} · {u.license.status} · {assigned} /{" "}
          {u.license.slots}
        </a>
      </div>
    </>
  );
}
