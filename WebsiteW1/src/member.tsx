import { useEffect, useState } from "react";
import { api, User } from "./api";
import { Avatar } from "./settings";
import { t } from "./ui";
import type { Flow } from "./auth";
type Card = {
  profile?: Pick<User, "username" | "display" | "avatar" | "bio" | "badges">;
  statistics?: { reports: number };
};
export function Member({ id, flow }: { id: string; flow: Flow }) {
  const [card, set] = useState<Card>(),
    [message, notify] = useState("");
  useEffect(() => {
    let active = true;
    if (id)
      api<Card>("profile/card", { kkid: id })
        .then((data) => {
          if (active) set(data);
        })
        .catch((e) => {
          if (active)
            notify(
              e.status === 404
                ? t("Карточка недоступна", "Card unavailable")
                : flow.errorText(e),
            );
        });
    return () => {
      active = false;
    };
  }, [id, flow]);
  const p = card?.profile;
  return (
    <>
      <h1>{t("Участники беты", "Beta members")}</h1>
      <section>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            location.hash = "member-" + new FormData(e.currentTarget).get("id");
          }}
        >
          <label>
            KK ID
            <input
              inputMode="numeric"
              name="id"
              required
              pattern="[1-9][0-9]{8}"
              defaultValue={id}
            />
          </label>
          <button className="primary">{t("Открыть", "Open")}</button>
        </form>
        {message && <p role="status">{message}</p>}
        {id && !card && !message && <p>…</p>}
        {p && (
          <>
            <div className="line wrap">
              <Avatar id={p.avatar} />
              <h2>{p.display}</h2>
              <small>@{p.username}</small>
            </div>
            <p>{p.bio}</p>
            <p>{p.badges.join(" · ")}</p>
          </>
        )}
        {card?.statistics && (
          <p>
            {t("Сохранено тестовых отчётов", "Saved test reports")} ·{" "}
            {card.statistics.reports}
          </p>
        )}
      </section>
    </>
  );
}
