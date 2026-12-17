import { useState } from "react";
import { players } from "../generated/rules";
import { Tabs, Picker, t } from "./ui";
function Chart({ person }: { person: number }) {
  const [cursor, set] = useState(99);
  const end = +(105.46 - person * 4.28).toFixed(2);
  const vals = Array.from({ length: 100 }, (_, j) =>
    j === 0
      ? 0
      : j === 99
        ? 1
        : Math.max(
            0,
            Math.min(
              1,
              j / 99 +
                Math.sin(j * 0.55 + person) * 0.086 +
                Math.cos(j * 2.9 + person) * 0.04 +
                Math.sin(j * 0.21) * 0.065,
            ),
          ),
  );
  const points = vals
    .map((v, j) => (j * 360) / 99 + "," + (96 - v * 86))
    .join(" ");
  return (
    <div className="plot big">
      <svg
        viewBox="0 0 360 100"
        preserveAspectRatio="none"
        width="100%"
        height="100%"
      >
        <defs>
          <linearGradient id="plot" x2="0" y2="1">
            <stop stopColor="#c7adff" stopOpacity=".24" />
            <stop offset="1" stopColor="#c7adff" stopOpacity="0" />
          </linearGradient>
        </defs>
        <polygon points={"0,100 " + points + " 360,100"} fill="url(#plot)" />
        <polyline
          points={points}
          fill="none"
          stroke="#c7adff"
          strokeWidth="2"
          vectorEffect="non-scaling-stroke"
        />
      </svg>
      <input
        type="range"
        min={0}
        max={99}
        value={cursor}
        aria-label="Trace"
        onChange={(e) => {
          set(+e.target.value);
          e.target.parentElement?.style.setProperty(
            "--cursor",
            (+e.target.value * 100) / 99 + "%",
          );
        }}
      />
      <b>{((end - 0.1) * vals[cursor] + 0.1).toFixed(2)} T</b>
    </div>
  );
}
export function Rankings({ detail }: { detail: boolean }) {
  const [period, choose] = useState(0),
    [day, date] = useState(0),
    [tab, show] = useState(0),
    [person, open] = useState(0),
    [favorites, save] = useState<number[]>([]),
    [query, search] = useState("");
  const days = ["17.12 · 18:00 UTC", "16.12 · 18:00 UTC"],
    periods = [t("За день", "Daily"), t("За всё время", "All-Time")];
  const score = (i: number) => 105.46 - i * 4.28 - day * 1.25,
    followed = favorites.includes(person);
  const avatar = (i: number) => (
    <span className="initial" aria-hidden>
      {players[i][0]}
    </span>
  );
  if (detail)
    return (
      <>
        <a href="/#rank">← {t("Рейтинги", "Leaderboards")}</a>
        <div className="line spread heading">
          <h1>{players[person]}</h1>
          <button
            className="secondary"
            onClick={() =>
              save(
                followed
                  ? favorites.filter((x) => x !== person)
                  : [...favorites, person],
              )
            }
          >
            {followed
              ? t("Не отслеживать", "Unfollow")
              : t("Отслеживать", "Follow")}
          </button>
        </div>
        <section>
          <div className="line">
            {avatar(person)}
            <p>Roblox · {t("Демоаватар", "Sample avatar")}</p>
          </div>
          <p>
            Daily Honey · {score(person).toFixed(2)} T　 #{person + 1}
          </p>
          <p>
            All-Time · {((105.46 - person * 4.28) * 67).toFixed(2)} T　 Personal
            best · —
          </p>
          <h2>{t("Мёд за день", "Daily honey")}</h2>
          <Chart person={person} />
          <p>
            {t("Позиции за 3 дня", "Rank over 3 days")}　#{person + 3} → #
            {person + 2} → #{person + 1}
          </p>
          <p>
            {t(
              "Демо · список хранится до обновления страницы. Уведомления отключены.",
              "Demo · follows last until reload. No notifications.",
            )}
          </p>
        </section>
      </>
    );
  return (
    <>
      <div className="line spread heading">
        <h1>{t("Рейтинги", "Leaderboards")}</h1>
        <small>{t("Демо · 10 игроков", "Demo · 10 players")}</small>
      </div>
      <div className="line spread wrap">
        <Tabs
          index={tab}
          labels={["Top 10", t("Отслеживаю", "Following")]}
          change={show}
        />
        <Picker
          title={t("Снимок", "Snapshot")}
          options={days}
          value={days[day]}
          change={(_, i) => date(i)}
        />
      </div>
      <section>
        <div className="line spread">
          <h2>Top Honeymakers</h2>
          <Picker
            title={t("Период", "Period")}
            options={periods}
            value={periods[period]}
            change={(_, i) => choose(i)}
          />
        </div>
        <input
          type="search"
          placeholder={t("Поиск игрока", "Search player")}
          value={query}
          onChange={(e) => search(e.target.value)}
        />
        {players.map(
          (x, i) =>
            (!tab || favorites.includes(i)) &&
            x.toLowerCase().includes(query.toLowerCase()) && (
              <div className="line row player" key={x}>
                <button
                  className="bare grow"
                  onClick={() => {
                    open(i);
                    search("");
                    show(0);
                    location.hash = "player";
                  }}
                >
                  #{i + 1}
                  {avatar(i)}
                  {x}
                  <span className="grow" />
                  {(score(i) * (period ? 67 : 1)).toFixed(2)} T
                </button>
              </div>
            ),
        )}
        <p>
          {tab && !favorites.length
            ? t(
                "Откройте профиль игрока для отслеживания",
                "Follow a player from their profile",
              )
            : t("Демо · выборка из 10 игроков", "Demo · sample of 10 players")}
        </p>
      </section>
    </>
  );
}
