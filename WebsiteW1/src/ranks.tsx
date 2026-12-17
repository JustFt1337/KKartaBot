import { t } from "./ui";

// An absent or withdrawn public provider is not an empty measured ranking.
// W0's isolated visual demo must never supply player identities or scores here.
export function Rankings({ detail }: { detail: boolean }) {
  return (
    <>
      {detail && <a href="/#rank">← {t("Рейтинги", "Leaderboards")}</a>}
      <div className="line spread heading">
        <h1>{detail ? t("Профиль игрока", "Player profile") : t("Рейтинги", "Leaderboards")}</h1>
      </div>
      <section aria-labelledby="rank-source-title" data-state="no-public-source">
        <h2 id="rank-source-title">
          {t("Нет подтверждённого источника", "No verified public source")}
        </h2>
        <p>{detail
          ? t("Мы не можем подтвердить профиль или позицию игрока без разрешённого источника рейтингов.",
              "Without an approved ranking source, we cannot verify a player profile or rank.")
          : t("Пока нет разрешённого источника для дневного, месячного и общего рейтингов. Позиции игроков не опубликованы.",
              "There is no approved source for daily, monthly or all-time rankings. No player positions are published.")}</p>
        <dl>
          <dt>{t("Охват", "Coverage")}</dt>
          <dd>{t("Неизвестен", "Unknown")}</dd>
          <dt>{t("Последнее обновление данных", "Last data update")}</dt>
          <dd>{t("Нет подтверждённого снимка", "No verified snapshot")}</dd>
        </dl>
        <a className="secondary" href="/#tools">{t("К игровым инструментам", "Back to game tools")}</a>
      </section>
    </>
  );
}
