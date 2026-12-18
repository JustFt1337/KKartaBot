import { Avatar, Catalog } from "./settings";
import { useState, FormEvent } from "react";
import { api, route, fragment, code, setTicket, User } from "./api";
import { Brand, t, Island, MapLines, Icon } from "./ui";
import type { workflows } from "../generated/phase";
export type Flow = ReturnType<typeof workflows>;
export function Authentication({
  user,
  flow,
  refresh,
}: {
  user: User | null;
  flow: Flow;
  refresh: () => Promise<void>;
}) {
  const [avatar, pick] = useState(""), [choosing, show] = useState(false);
  const [busy, lock] = useState(false),
    [sent, done] = useState(false),
    [error, fail] = useState("");
  const reg = route === "register" || user?.state === "bootstrap",
    recover = route === "recover",
    verify = route === "verify",
    finish = (verify || recover) && !!fragment;
  const login = !reg && !recover && !verify;
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy) return;
    lock(true);
    fail("");
    const f = new FormData(e.currentTarget);
    try {
      if (finish) {
        await api(recover ? "recover/finish" : "register/finish", {
          password: f.get("password"),
          token: fragment,
          ...(!recover ? { avatar } : {}),
        });
        location.assign(recover ? "/login" : "/account");
      } else if (reg || recover) {
        await api(reg ? "register/start" : "recover/start", {
          email: f.get("email"),
          username: f.get("username"),
          consent: f.has("consent"),
        });
        done(true);
      } else if (login) {
        const r = await api("login", {
          login: f.get("login"),
          password: f.get("password"),
          remember: f.has("remember"),
          ...(code ? { user_code: code } : {}),
        });
        setTicket(r.pair_ticket);
        await refresh();
      }
    } catch (err) {
      fail(
        err instanceof Error && err.message === "expired"
          ? t(
              "Ссылка истекла. Запросите новое письмо.",
              "Link expired. Request a new email.",
            )
          : flow.errorText(err),
      );
    } finally {
      lock(false);
    }
  }
  return (
    <main className="public">
      <section className="auth">
        <MapLines />
        <div className="authbrand">
          <Brand />
          Konturnaya Karta
        </div>
        <div className="authform">
          <h1>
            {sent
              ? t("Проверьте почту", "Check your inbox")
              : verify
                ? t("Подтвердите почту", "Verify email")
                : recover
                  ? t("Восстановить доступ", "Recover access")
                  : reg
                    ? t("Регистрация", "Register")
                    : t("Вход", "Sign in")}
          </h1>
          {sent ? (
            <p>
              {t(
                "Если запрос принят, откройте ссылку из письма в течение 15 минут.",
                "If eligible, follow the link in your inbox within 15 minutes.",
              )}
            </p>
          ) : verify && !finish ? (
            <p>
              {t(
                "Откройте ссылку из письма.",
                "Open the link from your email.",
              )}
            </p>
          ) : (
            <form onSubmit={submit}>
              {reg && !finish && (
                <>
                  <p>
                    {t(
                      "Пароль задаётся после подтверждения почты.",
                      "Set a password after verifying your email.",
                    )}
                  </p>
                  <label>
                    Username
                    <input
                      name="username"
                      required
                      pattern="[a-zA-Z0-9_]{3,30}"
                      autoComplete="username"
                    />
                  </label>
                </>
              )}
              {!finish && !login && (
                <label>
                  Email
                  <input
                    type="email"
                    name="email"
                    required
                    autoComplete="email"
                  />
                </label>
              )}
              {reg && !finish && (
                <label>
                  <input type="checkbox" name="consent" required />
                  {t(
                    "Принимаю условия и политику приватности",
                    "I accept the terms and privacy policy",
                  )}
                </label>
              )}
              {login && (
                <label>
                  {t("Имя пользователя или почта", "Username or email")}
                  <input name="login" autoComplete="username" required />
                </label>
              )}
              {finish && recover && (
                <p>
                  {t(
                    "Все устройства и Telegram будут отключены.",
                    "All devices and Telegram will be disconnected.",
                  )}
                </p>
              )}
              {finish && !recover && (
                <button type="button" className="secondary pickerbtn" onClick={() => show(true)}>
                  {avatar && <Avatar id={avatar} size={40} />}
                  {avatar ? t("Сменить аватар", "Change avatar") : t("Выбрать аватар", "Choose avatar")}
                </button>
              )}
              {(finish || login) && (
                <label>
                  {finish
                    ? t(
                        "Новый пароль · от 8 символов",
                        "New password · 8+ characters",
                      )
                    : t("Пароль", "Password")}
                  <input
                    type="password"
                    autoComplete={finish ? "new-password" : "current-password"}
                    name="password"
                    minLength={finish ? 8 : 1}
                    maxLength={128}
                    required
                  />
                </label>
              )}
              {login && (
                <label>
                  <input type="checkbox" name="remember" />
                  {t("Запомнить браузер", "Remember browser")}
                </label>
              )}
              <button disabled={busy || (finish && !recover && !avatar)} className="primary" type="submit">
                {busy
                  ? "…"
                  : finish
                    ? t("Подтвердить", "Confirm")
                    : login
                      ? t("Войти", "Sign in")
                      : t("Отправить ссылку", "Send link")}
                <Icon id="arrow" />
              </button>
            </form>
          )}
          {choosing && <Catalog required id={avatar} close={() => show(false)}
            pick={(id) => { pick(id); show(false); }} />}
          {error && <p role="alert">{error}</p>}
          {login ? (
            <>
              <Island create={() => flow.telegram(false)} />
              <a href="/pair">{t("Код устройства", "Device code")}</a>
              <div className="line spread">
                <a href="/recover">{t("Забыли пароль?", "Forgot password?")}</a>
                <a href="/register">{t("Создать аккаунт", "Register")}</a>
              </div>
            </>
          ) : (
            <a href="/login">{t("Войти", "Sign in")}</a>
          )}
          {reg && (
            <a href="/terms">
              {t("Условия и приватность", "Terms and privacy")}
            </a>
          )}
          {user?.state === "bootstrap" && (
            <button
              onClick={async () => {
                await api("logout");
                location.assign("/login");
              }}
            >
              {t("Выйти", "Sign out")}
            </button>
          )}
        </div>
      </section>
    </main>
  );
}
export function Email({ flow }: { flow: Flow }) {
  const [message, set] = useState(""),
    [busy, lock] = useState(false);
  return (
    <section>
      <h2>{t("Изменение почты", "Change email")}</h2>
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          if (busy) return;
          lock(true);
          const f = new FormData(e.currentTarget);
          try {
            if (fragment) {
              await api("email/finish", { token: fragment });
              location.assign("/login");
            } else {
              await api("email/start", Object.fromEntries(f));
              set(
                t(
                  "Если адрес доступен, откройте письмо в этом браузере в течение 15 минут.",
                  "If available, open the email in this browser within 15 minutes.",
                ),
              );
            }
          } catch (err) {
            set(flow.errorText(err));
          } finally {
            lock(false);
          }
        }}
      >
        {fragment ? (
          <p>
            {t(
              "Смена адреса отключит все устройства.",
              "Changing your email signs out all devices.",
            )}
          </p>
        ) : (
          <>
            <label>
              Email
              <input required type="email" name="email" />
            </label>
            <label>
              {t("Текущий пароль", "Current password")}
              <input
                required
                type="password"
                name="password"
                autoComplete="current-password"
              />
            </label>
          </>
        )}
        <button disabled={busy}>
          {fragment
            ? t("Подтвердить", "Confirm")
            : t("Отправить ссылку", "Send link")}
          <Icon id="arrow" />
        </button>
      </form>
      <p role="status">{message}</p>
    </section>
  );
}
