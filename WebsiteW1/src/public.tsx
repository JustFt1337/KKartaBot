import { Menu, titleOf } from "./navigation";
import { Picture } from "./picture";
import { cubKeys, itemKey } from "./assets";
import { bees } from "../generated/rules";
import { useState, useEffect } from "react";
import { t, Brand, Icon, Modal, MapLines, language, prefs, apply } from "./ui";
import media from "../generated/media.json";
import type { User } from "./api";
import { route } from "./api";
const products: {
  slug: string;
  name: string;
  variants: { sku: string; checkout: false }[];
}[] = [{ slug: "product", name: "Konturnaya Karta", variants: [] }];
const galleryNames = ["Appearance", "Palette", "Modal"];
const shot = (src: string) => (
  <svg
    className="studio-window"
    viewBox="216 41 812 548"
    role="img"
    aria-label="KartaUI"
  >
    <image href={src} width="1244" height="630" />
  </svg>
);
export function Controls({
  u,
  menu = false,
}: {
  u: User | null;
  menu?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const [motion, setMotion] = useState(() => prefs(u).motion);
  return (
    <div className="line">
      {!u && (
        <button
          className="bare"
          onClick={() => {
            language(t("en", "ru"));
            location.reload();
          }}
        >
          {t("EN", "RU")}
        </button>
      )}
      {u ? (
        <a className="bare" href="/settings#appearance" aria-label={t("Настройки", "Settings")}>
          <Icon id="tune" />
        </a>
      ) : (
        <button className="bare" aria-label={t("Внешний вид", "Appearance")} onClick={() => setOpen(true)}>
          <Icon id="tune" />
        </button>
      )}
      {menu && <Menu />}
      {!u && open && (
        <Modal title={t("Внешний вид", "Appearance")} close={() => setOpen(false)}>
          <h2>{t("Внешний вид", "Appearance")}</h2>
          <label className="line">
            <input
              type="checkbox"
              checked={motion}
              onChange={(event) => {
                const next = { ...prefs(), motion: event.target.checked };
                apply(next);
                setMotion(next.motion);
                try {
                  localStorage.setItem("kk-theme", JSON.stringify(next));
                } catch {
                  // Browsers with storage disabled still apply the choice for this page.
                }
              }}
            />
            {t("Уменьшить движение", "Reduced motion")}
          </label>
        </Modal>
      )}
    </div>
  );
}
export function Public({ u, page }: { u: User | null; page: string }) {
  const [gallery, show] = useState(""),
    detail = page === "product";
  const product = products[0];
  const help = helpText();
  useEffect(() => {
    if (page === "tools")
      document.getElementById("tools")?.parentElement?.scrollIntoView();
  }, [page]);
  return (
    <>
      <PublicHeader u={u} />
      <main className="public">
        {["terms", "privacy"].includes(route) ? (
          <section>
            <h1>{t("Условия и приватность", "Terms and privacy")}</h1>
            <p>
              {t(
                "Закрытый тест. Используйте только свои устройства и синтетические данные. Храним имя, email, хеш пароля и сеансы. Telegram подключается отдельно. При включении отчётов храним последний отчёт профиля. Отключение приёма удаляет его. Удалить аккаунт можно в разделе безопасности.",
                "Closed test. Use your own devices and synthetic data only. We store username, email, password hash and sessions. Telegram is optional. Only the last report per profile is retained. Disabling uploads removes it. Delete your account in Security.",
              )}
            </p>
            <a href={u ? "/profiles" : "/register"}>
              {u ? t("Профили", "Profiles") : t("Регистрация", "Register")}
            </a>
          </section>
        ) : help[page] ? (
          <section>
            <h1>{help[page][0]}</h1>
            <p>{help[page][1]}</p>
            <a href="/recover">{t("Восстановить доступ", "Recover access")}</a>
            <a href="/pair">Device Code</a>
          </section>
        ) : (
          <>
            <section className="hero">
              <MapLines />
              <div className="pitch">
                <small>BEE SWARM SIMULATOR</small>
                <h1>{product.name}</h1>
                <p>
                  {t(
                    "Игровой клиент и личный кабинет для управления профилями и анализа сессий.",
                    "Game client and workspace for managing profiles and reviewing sessions.",
                  )}
                </p>
                <div className="line">
                  <a
                    className="primary"
                    href={detail ? (u ? "/account" : "/login") : "/#product"}
                  >
                    {detail
                      ? u
                        ? "Workspace"
                        : t("Войти", "Sign in")
                      : t("О продукте", "View product")}
                    {!detail && <Icon id="arrow" />}
                  </a>
                  <a className="secondary" href={u ? "/profiles" : "/register"}>
                    {u
                      ? t("Профили", "Profiles")
                      : t("Регистрация", "Register")}
                  </a>
                </div>
                <small>
                  {t(
                    "Цена и срок доступа пока не утверждены",
                    "Pricing and duration to be confirmed",
                  )}
                </small>
              </div>
              <button
                className="client"
                aria-label="KartaUI"
                onClick={() => show(media.client)}
              >
                {shot(media.client)}
              </button>
            </section>
            {gallery && gallery !== "help" && (
              <Modal title="KartaUI" close={() => show("")}>
                {shot(gallery)}
              </Modal>
            )}
            {detail && (
              <section>
                <h2>{t("Доступ", "Access")}</h2>
                <div className="line wrap">
                  <small>{t("Вариант лицензии", "License option")} —</small>
                  <button disabled>{t("Купить", "Buy")}</button>
                  <a className="secondary" href="/activate">
                    {t("Активация", "Activate")}
                  </a>
                </div>
                <p>
                  {t(
                    "Подключение по коду устройства через KK Account. Оплата отключена.",
                    "Pair with KK Account using a device code. Checkout disabled.",
                  )}
                </p>
              </section>
            )}
            <div className="line spread heading">
              <h1 id="tools">{t("Игровые инструменты", "Game tools")}</h1>
              <small>{t("Без регистрации", "No sign-in")}</small>
            </div>
            <div className="grid">
              {["advisor", "rank", "recipe"].map((k, i) => (
                <a className="tile" href={"/#" + k} key={k}>
                  <div className="art">
                    {[
                      [2, 0, 1],
                      [2, 5, 9],
                      [8, 14, 10],
                    ][i].map((j) => (
                      <Picture
                        key={j}
                        size={52}
                        id={
                          i === 0
                            ? "bee3d:" + bees[j] + " Bee"
                            : i === 1
                              ? cubKeys[j]
                              : itemKey(j)
                        }
                      />
                    ))}
                  </div>
                  <div className="line spread">
                    <h2>{titleOf(k)}</h2>
                    <Icon id="up" />
                  </div>
                  <p>
                    {
                      [
                        t(
                          "Состав улья · модель Blue",
                          "Hive composition · Blue model",
                        ),
                        t("Источник рейтингов не подключён", "No ranking source connected"),
                        t(
                          "Материалы · время Blender",
                          "Materials · base Blender time",
                        ),
                      ][i]
                    }
                  </p>
                </a>
              ))}
            </div>
          </>
        )}
        <div className="line footer wrap">
          <button className="bare" onClick={() => show("help")}>
            FAQ · Changelog
          </button>
          <a href="/#builder">Hive Builder</a>
          <a href="/#bond">{titleOf("bond")}</a>
        </div>
        {gallery === "help" && (
          <Modal title="FAQ" close={() => show("")}>
            <h2>{t("Помощь", "Help")}</h2>
            <Help />
          </Modal>
        )}
        {detail && (
          <>
            <div className="grid gallery">
              {galleryNames.map((name) => (
                <button
                  className="client"
                  aria-label={name}
                  key={name}
                  onClick={() => show("/w1/" + name + ".jpg")}
                >
                  {shot("/w1/" + name + ".jpg")}
                </button>
              ))}
            </div>
          </>
        )}
      </main>
    </>
  );
}
export function PublicHeader({ u }: { u: User | null }) {
  const [help, set] = useState(false);
  return (
    <header>
      <Brand />
      <nav>
        <a href="/#product">Konturnaya Karta</a>
        <button
          className="bare"
          onClick={() => {
            const el = document.getElementById("tools");
            if (el) el.parentElement?.scrollIntoView();
            else location.href = "/#tools";
          }}
        >
          {t("Инструменты", "Tools")}
        </button>
        <button className="bare" onClick={() => set(true)}>
          {t("Помощь", "Help")}
        </button>
        <a href="/account">
          Workspace <Icon id="up" />
        </a>
      </nav>
      <Controls u={u} menu />
      <a className="primary" href={u ? "/account" : "/login"}>
        {u ? "Workspace" : t("Войти", "Sign in")}
      </a>
      {help && (
        <Modal title={t("Помощь", "Help")} close={() => set(false)}>
          <h2>{t("Помощь", "Help")}</h2>
          <Help />
        </Modal>
      )}
    </header>
  );
}
function Help() {
  return (
    <>
      {Object.entries(helpText()).map(([id, [label, body]]) => (
        <details key={id}>
          <summary>{label}</summary>
          <p>{body}</p>
          <a href={"/#" + id}>{label} ↗</a>
        </details>
      ))}
      <a href="https://t.me/KKarta_app" target="_blank" rel="noopener">
        Telegram ↗
      </a>
    </>
  );
}

function helpText() {
  const help: Record<string, [string, string]> = {
    faq: [
      "FAQ",
      t(
        "Где получить ключ? В закрытой бете ключ выдаёт владелец. Ссылка из письма действует 15 минут. Если она истекла, повторите запрос.",
        "Where can I get a key? Contact the beta owner. Email links expire in 15 minutes. Request a new link if needed.",
      ),
    ],
    docs: [
      t("Инструкция", "Documentation"),
      t(
        "Подтвердите почту, задайте пароль и активируйте ключ. В разделе «Профили» создайте профиль. Откройте KARTA, выберите вход через браузер и сверьте код. Подтвердите только своё устройство.",
        "Verify email, choose a password and activate your key. Create a game profile. Sign in through the browser from KARTA and compare codes. Approve only your own device.",
      ),
    ],
    changes: [
      "Changelog",
      t(
        "W1 · Кабинет KK Account, профили, лицензии и настройки. История игровой статистики пока недоступна.",
        "W1 · KK Account, profiles, licenses and preferences. Game history is planned.",
      ),
    ],
    support: [
      t("Поддержка", "Support"),
      t(
        "При проблемах со входом восстановите пароль. Для вопросов по доступу сообщите владельцу KK ID и время ошибки. Никому не передавайте пароль, ключ или код.",
        "Recover your password if sign-in fails. For access issues, give the owner your KK ID and error time. Never share passwords, keys or codes.",
      ),
    ],
  };
  return help;
}
