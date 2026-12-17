import { Picture } from "./picture";
import { AccountLinks } from "./navigation";
import { entries, imageFor } from "./assets";
import { useState, useEffect } from "react";
import { api, Appearance, User, fragment } from "./api";
import { t, prefs, apply, Modal, Tabs, Picker, Icon } from "./ui";
import avatars from "../../kk/avatars.json";
import type { Flow } from "./auth";
const items = Object.entries(avatars);
// W0 groups show renderable portraits. Keep every server ID available in search
// and when the distribution pack contains no artwork for the group.
const groups = ["bee3d:", "npc:", "cub:"].map((prefix) => {
  const members = items.filter(([key]) => key.startsWith(prefix));
  const rendered = members.filter(([key]) => imageFor(key));
  return rendered.length ? rendered : members;
});
function nameOf(id: string) {
  return items.find(([key]) => key === id)?.[1][0] || "KARTA";
}
export function Avatar({ id, size = 44 }: { id: string; size?: number }) {
  const src = imageFor(id);
  if (src)
    return (
      <span className="avatar">
        <img
          src={src}
          width={size}
          height={size}
          title={nameOf(id)}
          alt={nameOf(id)}
        />
      </span>
    );
  return (
    <span
      className="avatar monogram"
      style={{ width: size, height: size }}
      title={nameOf(id)}
    >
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
  id,
}: {
  pick: (id: string) => void;
  close: () => void;
  id: string;
}) {
  const [chosen, select] = useState(id),
    [q, search] = useState(""),
    [group, set] = useState(
      id.startsWith("npc:") ? 1 : id.startsWith("cub:") ? 2 : 0,
    );
  const query = q.trim().toLowerCase();
  const visible = query
    ? items.filter(([key, [name]]) =>
        [name, ...(entries.get(key)?.aliases || [])]
          .join(" ")
          .toLowerCase()
          .includes(query),
      )
    : groups[group];
  return (
    <Modal title="Avatar" close={close}>
      <h2>{t("Выберите аватар", "Choose avatar")}</h2>
      <div id="preview-avatar">
        <div className="line">
          <Avatar id={chosen} size={78} />
          <b>{nameOf(chosen)}</b>
        </div>
      </div>
      <div id="avatar-tabs">
        <Tabs
          labels={[t("Пчёлы", "Bees"), t("Медведи", "Bears"), "Cub Buddies"]}
          index={group}
          change={(i) => {
            set(i);
            search("");
          }}
        />
      </div>
      <input
        id="avatar-search"
        type="search"
        placeholder={t("Найти персонажа", "Find a character")}
        aria-label="Search"
        value={q}
        onChange={(e) => search(e.target.value)}
      />
      <div id="candidates" className="picker catalog">
        {visible.map(([key, [name]]) => (
          <button
            type="button"
            className={chosen === key ? "on" : ""}
            aria-pressed={chosen === key}
            key={key}
            onClick={() => select(key)}
          >
            <Picture id={key} size={54} />
            <span>{name.replace(/ Bee$/, "")}</span>
          </button>
        ))}
        {!visible.length && (
          <p>{t("Нет доступных портретов", "No matching portraits")}</p>
        )}
      </div>
      <div className="line spread">
        <button type="button" onClick={() => select("")}>
          {t("Сбросить", "Reset")}
        </button>
        <button type="button" className="primary" onClick={() => pick(chosen)}>
          {t("Сохранить", "Save")}
        </button>
      </div>
    </Modal>
  );
}
export function Style({
  p,
  set,
  account = false,
}: {
  p: Appearance;
  account?: boolean;
  set: (p: Appearance) => void;
}) {
  return (
    <>
      <h3>{t("Стиль интерфейса", "Interface style")}</h3>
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
      <h3>{t("Цветовой режим", "Color mode")}</h3>
      <div className="line wrap">
        {(["dark", "light", "system"] as const).map((theme, i) => (
          <button
            type="button"
            key={theme}
            aria-pressed={p.theme === theme}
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
      <p>
        {account
          ? t(
              "Настройки сохраняются в KK Account.",
              "Preferences are saved in KK Account.",
            )
          : t(
              "Стиль и цветовой режим сохраняются отдельно в этом браузере.",
              "Style and color mode are stored independently in this browser.",
            )}
      </p>
    </>
  );
}
export function Settings({ u, flow }: { u: User; flow: Flow }) {
  const [tab, change] = useState(fragment === "appearance" ? 1 : 0),
    [lang, locale] = useState(u.lang === "ru" ? "Русский" : "English"),
    [zone, tz] = useState(u.tz),
    [p, set] = useState(prefs(u)),
    [avatar, pick] = useState(u.avatar),
    [show, toggle] = useState(false),
    [display, rename] = useState(u.display),
    [bio, edit] = useState(u.bio),
    [msg, status] = useState(""),
    [busy, lock] = useState(false);
  useEffect(() => apply(p), [p]);
  return (
    <>
      <Tabs
        labels={[
          t("Профиль", "Profile"),
          t("Вид", "Appearance"),
          t("Защита", "Security"),
          t("Доступ", "Access"),
          t("Приватность", "Privacy"),
        ]}
        index={tab}
        change={change}
      />
      <section className="formbox">
        <form
          id="profile"
          onSubmit={async (e) => {
            e.preventDefault();
            if (busy) return;
            lock(true);
            const data = new FormData(e.currentTarget);
            try {
              await api("settings", {
                ...Object.fromEntries(data),
                lang: lang === "English" ? "en" : "ru",
                tz: zone,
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
          <div hidden={tab !== 0}>
            <div className="line">
              <Avatar id={avatar} size={72} />
              <div>
                <h2>{display || u.username}</h2>
                <small>{u.badges.join("　·　")}</small>
              </div>
            </div>
            <button
              className="secondary pickerbtn"
              type="button"
              onClick={() => toggle(true)}
            >
              {t("Выбрать аватар", "Choose avatar")}
            </button>
            {show && (
              <Catalog
                id={avatar}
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
              Username
              <input readOnly value={u.username} />
            </label>
            <label>
              Bio
              <textarea
                maxLength={300}
                value={bio}
                onChange={(e) => edit(e.target.value)}
              />
            </label>
            <button
              className="bare"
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
          <div hidden={tab !== 2}>
            <p>Email · {u.email}</p>
            <a href="/security">
              {t("Пароль, MFA и сеансы", "Password, MFA and sessions")}
            </a>
            <p>Telegram · {u.telegram || "—"}</p>
            <a href="/pair" className="secondary">
              {t("Подключить устройство", "Connect device")}
            </a>
          </div>
          <div hidden={tab !== 3}>
            <p>
              {t("Лицензия", "License")} · {u.license.status}
            </p>
            <a className="secondary" href="/activate">
              {t("Активировать ключ", "Activate key")}
            </a>
            <div className="account-links">
              <AccountLinks u={u} />
            </div>
          </div>
          <div hidden={tab !== 4}>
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
          </div>
          <div hidden={tab !== 1}>
            <Style p={p} set={set} account />
            <p>{t("Язык", "Language")}</p>
            <Picker
              title={t("Язык", "Language")}
              options={["Русский", "English"]}
              value={lang}
              change={locale}
            />
            <p>{t("Часовой пояс", "Time zone")}</p>
            <Picker
              title={t("Часовой пояс", "Time zone")}
              options={Array.from(
                new Set(["UTC", zone, ...Intl.supportedValuesOf("timeZone")]),
              )}
              value={zone}
              change={tz}
            />
            <p>{t("Формат", "Format")}</p>
            <Picker
              title={t("Формат чисел", "Number format")}
              value={p.numbers}
              options={["auto", "ru-RU", "en-US"]}
              change={(v) => set({ ...p, numbers: v as Appearance["numbers"] })}
            />
            <label>
              <input
                type="checkbox"
                checked={p.motion}
                onChange={(e) => set({ ...p, motion: e.target.checked })}
              />
              {t("Уменьшить движение", "Reduced motion")}
            </label>
          </div>
          <button
            hidden={tab === 2 || tab === 3}
            className="primary"
            disabled={busy}
          >
            {t("Сохранить", "Save")}
          </button>
          <p role="status">{msg}</p>
        </form>
      </section>
    </>
  );
}
