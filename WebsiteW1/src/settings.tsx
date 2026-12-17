import { imageFor } from "./assets";
import { useState, useEffect } from "react";
import { api, Appearance, User } from "./api";
import { t, prefs, apply, Modal, Picker, Icon } from "./ui";
import avatars from "../../kk/avatars.json";
import type { Flow } from "./auth";
const items = Object.entries(avatars);
function nameOf(id: string) {
  return items.find(([key]) => key === id)?.[1][0] || "KARTA";
}
export function Avatar({ id }: { id: string }) {
  const src = imageFor(id);
  if (src)
    return (
      <span className="avatar">
        <img
          src={src}
          width="44"
          height="44"
          title={nameOf(id)}
          alt={nameOf(id)}
        />
      </span>
    );
  return (
    <span className="avatar monogram" title={nameOf(id)}>
      {nameOf(id)
        .split(" ")
        .map((x) => x[0])
        .join("")
        .slice(0, 2)}
    </span>
  );
}
function Catalog({
  pick,
  close,
}: {
  pick: (id: string) => void;
  close: () => void;
}) {
  const [group, change] = useState(0),
    [q, search] = useState("");
  return (
    <Modal title="Avatar" close={close}>
      <h2>{t("Выберите аватар", "Choose avatar")}</h2>
      <div className="tabs">
        {[t("Пчёлы", "Bees"), t("Медведи", "Bears"), "NPC", "Cub Buddies"].map(
          (v, i) => (
            <button
              type="button"
              className={group === i ? "on" : ""}
              key={i}
              onClick={() => change(i)}
            >
              {v}
            </button>
          ),
        )}
      </div>
      <input
        type="search"
        placeholder={t("Поиск", "Search")}
        aria-label="Search"
        value={q}
        onChange={(e) => search(e.target.value)}
      />
      <p>
        {t(
          "Для изображений без разрешения на публикацию показаны инициалы.",
          "Initials appear where artwork is unavailable for distribution.",
        )}
      </p>
      <div className="catalog">
        {items
          .filter(
            ([id, [name]]) =>
              (id.startsWith("bee3d:")
                ? 0
                : id.startsWith("cub:")
                  ? 3
                  : name.includes("Bear")
                    ? 1
                    : 2) === group &&
              name.toLowerCase().includes(q.toLowerCase()),
          )
          .map(([id, [name]]) => (
            <button type="button" key={id} onClick={() => pick(id)}>
              <Avatar id={id} />
              {name}
            </button>
          ))}
      </div>
      <button type="button" onClick={() => pick("")}>
        {t("Сбросить", "Reset")}
      </button>
    </Modal>
  );
}
export function Style({
  p,
  set,
}: {
  p: Appearance;
  set: (p: Appearance) => void;
}) {
  return (
    <>
      <h2>{t("Внешний вид", "Appearance")}</h2>
      <div className="theme-grid">
        {(["Graphite", "Soft Glass", "Native"] as const).map((skin, i) => (
          <button
            key={skin}
            className={"theme-choice " + (p.skin === skin ? "selected" : "")}
            type="button"
            aria-pressed={p.skin === skin}
            onClick={() => set({ ...p, skin })}
          >
            <span className={"theme-thumb thumb-" + i}>
              <i />
              <span>
                <b />
                <em />
                <em />
              </span>
            </span>
            <b>{i === 2 ? "Karta Native" : skin}</b>
          </button>
        ))}
      </div>
      <div className="line wrap">
        {(["dark", "light", "system"] as const).map((theme, i) => (
          <button
            type="button"
            key={theme}
            className={p.theme === theme ? "primary" : ""}
            onClick={() => set({ ...p, theme })}
          >
            {
              [
                t("Тёмная", "Dark"),
                t("Светлая", "Light"),
                t("Системная", "System"),
              ][i]
            }
          </button>
        ))}
      </div>
      <label>
        <input
          type="checkbox"
          checked={p.motion}
          onChange={(e) => set({ ...p, motion: e.target.checked })}
        />
        {t("Уменьшить движение", "Reduced motion")}
      </label>
    </>
  );
}
export function Settings({ u, flow }: { u: User; flow: Flow }) {
  const [p, set] = useState(prefs(u)),
    [avatar, pick] = useState(u.avatar),
    [show, toggle] = useState(false),
    [display, rename] = useState(u.display),
    [bio, edit] = useState(u.bio),
    [msg, status] = useState(""),
    [busy, lock] = useState(false);
  useEffect(() => apply(p), [p]);
  return (
    <form
      onSubmit={async (e) => {
        e.preventDefault();
        if (busy) return;
        lock(true);
        const data = new FormData(e.currentTarget);
        try {
          await api("settings", {
            ...Object.fromEntries(data),
            display,
            bio,
            avatar,
            appearance: p,
            public: data.has("public"),
          });
          location.reload();
        } catch (err) {
          status(flow.errorText(err));
          lock(false);
        }
      }}
    >
      <div className="split">
        <div>
          <section>
            <div className="line wrap">
              <Avatar id={avatar} />
              <h2>{display || u.username}</h2>
              <small>@{u.username}</small>
            </div>
            <p>{bio}</p>
            <div className="line wrap">
              {u.badges.map((b) => (
                <small key={b}>{b}</small>
              ))}
              <button
                type="button"
                onClick={async () => {
                  try {
                    await navigator.clipboard.writeText(String(u.kkid));
                    status(t("Скопировано", "Copied"));
                  } catch {
                    status(String(u.kkid));
                  }
                }}
              >
                KK ID · {u.kkid}
                <Icon id="copy" />
              </button>
            </div>
            <button type="button" onClick={() => toggle(true)}>
              {t("Аватар", "Avatar")} · {nameOf(avatar)}
            </button>
            {show && (
              <Catalog
                pick={(id) => {
                  pick(id);
                  toggle(false);
                }}
                close={() => toggle(false)}
              />
            )}
            <label>
              {t("Имя", "Display name")}
              <input
                maxLength={48}
                value={display}
                onChange={(e) => rename(e.target.value)}
              />
            </label>
            <label>
              Bio
              <textarea
                maxLength={300}
                value={bio}
                onChange={(e) => edit(e.target.value)}
              />
            </label>
          </section>
          <section>
            <h2>{t("Приватность", "Privacy")}</h2>
            <p>
              {t(
                "По KK ID участники беты смогут видеть имя, био, аватар и значки или количество сохранённых тестовых отчётов. Ульи и коллекции остаются локальными.",
                "Beta members can look up the name, bio, avatar and badges or the saved test report count by KK ID. Hives and collections remain local.",
              )}
            </p>
            <label>
              <input
                type="checkbox"
                name="public"
                defaultChecked={!!u.appearance && !!u.public}
              />
              {t("Профиль", "Profile")}
            </label>
            <a href={"/#member-" + u.kkid}>
              {t("Посмотреть сохранённую карточку", "View saved member card")}
            </a>
            {(["hives", "statistics", "collections"] as const).map((key, i) => (
              <label key={key}>
                <input
                  type="checkbox"
                  checked={p[key]}
                  onChange={(e) => set({ ...p, [key]: e.target.checked })}
                />
                {t(["Ульи", "Статистика", "Коллекции"][i], key)}{" "}
                {key !== "statistics" && t(" · запланировано", " · planned")}
              </label>
            ))}
          </section>
        </div>
        <div>
          <section>
            <Style p={p} set={set} />
            <label>
              {t("Язык", "Language")}
              <select name="lang" defaultValue={u.lang}>
                <option value="ru">Русский</option>
                <option value="en">English</option>
              </select>
            </label>
            <label>
              {t("Часовой пояс", "Time zone")}
              <input required name="tz" defaultValue={u.tz} list="zones" />
            </label>
            <datalist id="zones">
              {Intl.supportedValuesOf("timeZone").map((x) => (
                <option key={x}>{x}</option>
              ))}
            </datalist>
            <Picker
              title={t("Формат чисел", "Number format")}
              value={p.numbers}
              options={["auto", "ru-RU", "en-US"]}
              change={(v) => set({ ...p, numbers: v as Appearance["numbers"] })}
            />
          </section>
          <button className="primary" disabled={busy}>
            {t("Сохранить", "Save")}
          </button>
          <p role="status">{msg}</p>
        </div>
      </div>
    </form>
  );
}
