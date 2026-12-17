import { useState } from "react";
import { t, Brand, Icon, Modal, MapLines, prefs, apply, language } from "./ui";
import { Style } from "./settings";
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
export function Controls({ u }: { u: User | null }) {
  const [open, set] = useState(false),
    [p, change] = useState(prefs(u));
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
        <a className="bare" href="/settings" aria-label="Settings">
          <Icon id="tune" />
        </a>
      ) : (
        <button className="bare" aria-label="Design" onClick={() => set(true)}>
          <Icon id="tune" />
        </button>
      )}
      {open && (
        <Modal close={() => set(false)} title="Design">
          <Style
            p={p}
            set={(v) => {
              localStorage.setItem("kk-theme", JSON.stringify(v));
              change(v);
              apply(v);
            }}
          />
        </Modal>
      )}
    </div>
  );
}
export function Public({ u, page }: { u: User | null; page: string }) {
  const [gallery, show] = useState(""),
    detail = page === "product";
  const product = products[0];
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
  return (
    <>
      <header>
        <Brand />
        <nav>
          <a href="/#product">{t("Продукт", "Product")}</a>
          <a href="/#tools">{t("Инструменты", "Tools")}</a>
          <a href="/#docs">{t("Помощь", "Help")}</a>
          {!u && (
            <a href="/account">
              Workspace <Icon id="up" />
            </a>
          )}
        </nav>
        <Controls u={u} />
        <a className="primary" href={u ? "/account" : "/login"}>
          {u ? "Workspace" : t("Войти", "Sign in")}
        </a>
      </header>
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
                <div className="line wrap">
                  <a
                    className="primary"
                    href={detail ? "/activate" : "/#product"}
                  >
                    {detail
                      ? t("Активировать ключ", "Activate key")
                      : t("О продукте", "View product")}
                    <Icon id="arrow" />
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
            {gallery && (
              <Modal title="KartaUI" close={() => show("")}>
                {shot(gallery)}
              </Modal>
            )}
            {detail && (
              <section>
                <h2>KK Account</h2>
                <p>{help.docs[1]}</p>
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
                <button disabled>
                  {t("Покупка отключена", "Checkout disabled")}
                </button>
              </section>
            )}
            <div className="line spread heading">
              <h1 id="tools">{t("Игровые инструменты", "Game tools")}</h1>
              <small>{t("Без регистрации", "No sign-in")}</small>
            </div>
            <div className="grid">
              {["advisor", "builder", "recipe"].map((k, i) => (
                <a className="tile" href={"/#" + k} key={k}>
                  <div className="art">
                    <Icon id={k} />
                  </div>
                  <div className="line spread">
                    <h2>
                      {["Hive Advisor", "Hive Builder", "Recipe Calculator"][i]}
                    </h2>
                    <Icon id="up" />
                  </div>
                  <p>
                    {
                      [
                        t("Состав и источники Focus", "Composition and Focus"),
                        t(
                          "Пчёлы, мутации и экипировка",
                          "Bees, mutations and gear",
                        ),
                        t(
                          "Материалы и время крафта",
                          "Materials and crafting time",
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
          {Object.entries(help).map(([id, [label]]) => (
            <a key={id} href={"/#" + id}>
              {label}
            </a>
          ))}
          <a href="/#bond">Bond Calculator</a>
          <a href="/#rank">Leaderboards</a>
        </div>
      </main>
    </>
  );
}
