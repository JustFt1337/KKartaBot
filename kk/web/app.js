"use strict";
let en = (localStorage.getItem("kk-lang") || navigator.language).startsWith(
  "en",
);
const t = (ru, english) => (en ? english : ru);
const main = document.querySelector("main");
const lang = document.querySelector("#lang");
lang.textContent = en ? "RU" : "EN";
document.documentElement.lang = en ? "en" : "ru";
lang.onclick = () => {
  localStorage.setItem("kk-lang", en ? "ru" : "en");
  if (pendingCode) {
    location.replace("/pair#" + pendingCode);
    location.reload();
    return;
  }
  if (token) {
    en = !en;
    lang.textContent = en ? "RU" : "EN";
    document.documentElement.lang = en ? "en" : "ru";
    render();
  } else location.reload();
};
let route = location.pathname.slice(1) || "home";
let pendingCode =
  location.pathname === "/pair" && /^#[A-Z2-7]{10}$/.test(location.hash)
    ? location.hash.slice(1)
    : "";
let pairTicket = null;
const token = ["verify", "recover"].includes(route)
  ? location.hash.slice(1)
  : "";
if (route === "admin" && location.hash)
  sessionStorage.setItem("kk-command", location.hash.slice(1));
history.replaceState(null, "", location.pathname);
let csrf,
  user,
  timer,
  busy = false;
function el(tag, attrs, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs || {})) {
    if (typeof value === "function") node.addEventListener(key, value);
    else if (value !== false) node.setAttribute(key, value);
  }
  node.append(
    ...children.filter((c) => c !== null && c !== undefined && c !== false),
  );
  return node;
}
const block = (...children) => el("div", { class: "stack" }, ...children);
const row = (...children) => el("div", { class: "row" }, ...children);
const tag = (text) => el("span", { class: "eyebrow" }, text);
const p = (text) => el("p", {}, text);
const card = (title, ...children) =>
  el("article", {}, el("h2", {}, title), ...children);
const link = (href, text, cls = "") => el("a", { href, class: cls }, text);
const button = (text, click, cls = "") =>
  el("button", { type: "button", click, class: cls }, text);
const date = (value) =>
  value ? new Date(value * 1000).toLocaleString(en ? "en-GB" : "ru-RU") : "—";
const details = (title, ...children) =>
  el("details", {}, el("summary", {}, title), ...children);
function records(value) {
  const labels = {
    username: t("Пользователь", "Username"),
    uid: "UID",
    kkid: "KK ID",
    role: t("Роль", "Role"),
    state: t("Состояние", "State"),
    status: t("Статус", "Status"),
    badge: t("Значок", "Badge"),
    batch: t("Партия", "Batch"),
    comment: t("Комментарий", "Comment"),
    days: t("Дни", "Days"),
    count: t("Количество", "Count"),
    used: t("Занято", "Used"),
    activated: t("Активировано", "Activated"),
    uses: t("Активаций", "Activations"),
    expires: t("До", "Expires"),
    last_seen: t("Последняя связь", "Last seen"),
    mask: t("Маска", "Mask"),
    accounts: t("Аккаунты", "Accounts"),
    queue: t("Очередь", "Queue"),
    database: t("База данных", "Database"),
    trial: t("Пробный период", "Trial"),
    users: t("Пользователи", "Users"),
    keys: t("Ключи", "Keys"),
    license: t("Лицензия", "License"),
    devices: t("Устройства", "Devices"),
    profiles: t("Профили", "Profiles"),
    badges: t("Значки", "Badges"),
    features: t("Функции", "Features"),
    rev: t("Ревизия", "Revision"),
    slots: t("Лимит профилей", "Profile limit"),
    created: t("Создано", "Created"),
    ends: t("Окончание", "Ends"),
    at: t("Время", "Time"),
    action: t("Действие", "Action"),
    reason: t("Причина", "Reason"),
    events: t("События", "Events"),
    actor: t("Исполнитель", "Actor"),
    changes: t("Изменения", "Changes"),
    start: t("Начало", "Start"),
    end: t("Конец", "End"),
    balance: t("Баланс", "Balance"),
    net: t("Итого", "Net"),
    coverage: t("Покрытие", "Coverage"),
    rate: t("Темп", "Rate"),
    counters: t("Счётчики", "Counters"),
  };
  if (Array.isArray(value)) {
    if (!value.length) return p(t("Нет записей", "No entries"));
    return block(
      ...value.map((x, i) =>
        typeof x === "object" && x
          ? details(
              x.username || x.name || x.mask || x.action || "#" + (i + 1),
              records(x),
            )
          : el("code", {}, String(x)),
      ),
    );
  }
  if (!Object.keys(value).length) return p(t("Готово", "Done"));
  return block(
    ...Object.entries(value).map(([k, v]) => {
      const title = Object.hasOwn(labels, k)
        ? labels[k]
        : k.replaceAll("_", " ");
      if (v && typeof v === "object") return block(tag(title), records(v));
      if (k === "changes" && typeof v === "string")
        return details(title, records(JSON.parse(v)));
      if (
        [
          "at",
          "ends",
          "created",
          "activated",
          "issued",
          "seen",
          "expires",
          "start",
          "end",
        ].includes(k) &&
        typeof v === "number" &&
        v > 1000000000
      )
        v = date(v);
      return row(p(title), el("strong", {}, String(v ?? "—")));
    }),
  );
}
function svg(name, attrs) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", name);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  return node;
}
function icon(d) {
  const node = svg("svg", {
    viewBox: "0 0 24 24",
    width: 20,
    height: 20,
    "aria-hidden": true,
    fill: "none",
    stroke: "currentColor",
    "stroke-width": 1.65,
    "stroke-linejoin": "round",
    "stroke-linecap": "round",
  });
  node.append(svg("path", { d }));
  return node;
}
// A contour drawing derived from a continuous height field. No remote assets.
function terrain() {
  const map = svg("svg", {
    viewBox: "0 0 540 192",
    class: "map",
    "aria-hidden": true,
    fill: "none",
  });
  for (let i = 0; i < 38; i++) {
    let d = "";
    for (let x = 0; x <= 540; x += 3) {
      const peak = (center, width) => Math.exp(-((x - center) ** 2) / width);
      const y =
        114 +
        i * 1.95 -
        (95 * peak(332 - i, 3100) +
          50 * peak(406 - i * 2, 2100) +
          44 * peak(137 + i, 5700) +
          9 * Math.sin(x / 25 + i / 9)) *
          Math.exp((-i * i) / 1050);
      d += (x ? " L" : "M") + x + " " + y.toFixed(1);
    }
    map.append(
      svg("path", {
        d,
        stroke: i % 6 ? "currentColor" : "#eab0d8",
        opacity: 0.8 - i * 0.017,
        "stroke-width": i % 6 ? 0.8 : 1.35,
      }),
    );
  }
  map.append(
    svg("circle", { cx: 332, cy: 9, r: 4, fill: "currentColor" }),
    svg("circle", {
      cx: 332,
      cy: 9,
      r: 10,
      stroke: "currentColor",
      opacity: 0.4,
    }),
  );
  return map;
}
function field(name, title, type = "text", value = "", opts = {}) {
  const input = el("input", {
    name,
    type,
    value,
    required: type !== "checkbox",
    ...opts,
  });
  if (type === "checkbox")
    return el(
      "label",
      {},
      el("input", { type, name, checked: !!value, ...opts }),
      title,
    );
  if (type === "password") {
    input.autocomplete = opts.autocomplete || "current-password";
    const show = button(
      icon("M2 12Q12 -3 22 12Q12 27 2 12M15 12a3 3 0 1 1-6 0a3 3 0 1 1 6 0"),
      () => {
        input.type = input.type === "password" ? "text" : "password";
        show.setAttribute("aria-pressed", input.type === "text");
        show.setAttribute(
          "aria-label",
          input.type === "text"
            ? t("Скрыть пароль", "Hide password")
            : t("Показать пароль", "Show password"),
        );
      },
    );
    show.setAttribute("aria-label", t("Показать пароль", "Show password"));
    input.id = "pass-" + crypto.randomUUID();
    return el(
      "div",
      {},
      el("label", { for: input.id }, title),
      el("span", { class: "pass" }, input, show),
    );
  }
  return el("label", {}, title, input);
}
const pass = (name = "password", fresh = false) =>
  field(
    name,
    fresh
      ? t("Новый пароль · от 8 символов", "New password · 8+ characters")
      : t("Пароль", "Password"),
    "password",
    "",
    fresh
      ? { minlength: 8, maxlength: 128, autocomplete: "new-password" }
      : {},
  );
const check = (name, title, value = false, required = false) =>
  field(name, title, "checkbox", value, { required });
const select = (name, title, options) =>
  el(
    "label",
    {},
    title,
    el(
      "select",
      { name, required: true },
      ...options.map(([value, text, selected]) =>
        el("option", { value, selected: !!selected }, text),
      ),
    ),
  );
function notify(text, error = false) {
  const status = document.querySelector("#status");
  clearTimeout(timer);
  status.className = error ? "error" : "";
  status.textContent = text;
  timer = setTimeout(() => status.replaceChildren(), 6500);
}
async function api(op, data = {}) {
  const res = await fetch("/kk/v1/" + op, {
    ...(op === "csrf"
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-CSRF": csrf },
          body: JSON.stringify(data),
        }),
    signal: AbortSignal.timeout(15000),
    cache: "no-store",
  });
  const result = await res.json();
  if (result.csrf) csrf = result.csrf;
  if (!res.ok)
    throw Object.assign(new Error(result.error), { status: res.status });
  return result;
}
function errorText(e) {
  const messages = {
    expired: t(
      "Код устарел или запрос отменён. Получите новый код в KARTA.",
      "Code expired or cancelled. Request a new code in KARTA.",
    ),
    limit: t(
      "Последнее место уже занято. Выберите профиль.",
      "The last slot was taken. Choose a profile.",
    ),
    confirm_password: t(
      "Подтвердите пароль ещё раз.",
      "Confirm your password again.",
    ),
    blocked: t("Аккаунт заблокирован.", "Account blocked."),
    account_suspended: t("Аккаунт заблокирован.", "Account suspended."),
    no_license: t(
      "Нет активной лицензии. Активируйте ключ.",
      "No active license. Activate a key.",
    ),
    license_expired: t("Срок лицензии истёк.", "License expired."),
    license_revoked: t("Лицензия отозвана.", "License revoked."),
    feature: t(
      "Эта функция не входит в вашу лицензию.",
      "This feature is not included in your license.",
    ),
    profile: t("Профиль отключён или не найден.", "Profile is inactive or missing."),
    device_revoked: t(
      "Устройство отозвано. Подключите его заново.",
      "Device revoked. Connect it again.",
    ),
    device_expired: t(
      "Сессия устройства истекла. Подключите его заново.",
      "Device session expired. Connect it again.",
    ),
    existing_license: t(
      "Лицензия уже существует. Подтвердите замену явно.",
      "A license already exists. Explicitly confirm replacement.",
    ),
    revision: t(
      "Лицензия изменилась. Обновите данные.",
      "The license changed. Refresh it.",
    ),
    sending: t(
      "Отчёт ещё отправляется. Повторите позже.",
      "A report is still being sent. Try again later.",
    ),
    mfa: t("Неверный код TOTP.", "Invalid TOTP code."),
    otp_used: t("Этот код уже использован. Возьмите следующий.", "This code was already used. Use the next one."),
    permission: t("Недостаточно прав.", "Permission denied."),
    protected: t("Этот аккаунт защищён.", "This account is protected."),
    confirm: t("Подтвердите действие.", "Confirm the action."),
    invalid_credentials: t(
      "Неверное имя, почта или пароль.",
      "Incorrect username, email or password.",
    ),
    duplicate: t(
      "Название или Roblox ID уже используются.",
      "Name or Roblox ID already in use.",
    ),
    user_code: t(
      "Введите 10 символов с экрана KARTA.",
      "Enter the 10 characters from KARTA.",
    ),
  };
  if (Object.hasOwn(messages, e.message)) return messages[e.message];
  if (!e.status)
    return t(
      "Сервер недоступен. Проверьте соединение и повторите.",
      "Server unavailable. Check your connection and retry.",
    );
  return (
    ({
      401: t(
        "Проверьте данные или войдите снова.",
        "Check credentials or sign in again.",
      ),
      403: t(
        "Нет доступа. Проверьте подтверждение и лицензию.",
        "Access denied. Check verification and license.",
      ),
      409: t(
        "Данные уже используются или изменились.",
        "Already used or changed.",
      ),
      429: t(
        "Слишком много попыток. Попробуйте позже.",
        "Too many attempts. Try later.",
      ),
    }[e.status] || t("Не удалось выполнить запрос.", "Request failed.")) +
    " · " +
    e.message
  );
}
function form(op, title, fields = [], done, cls = "primary") {
  const submit = el("button", { class: cls, type: "submit" }, title);
  const f = el("form", {}, ...fields, submit);
  f.onsubmit = async (e) => {
    e.preventDefault();
    if (busy) return;
    busy = submit.disabled = true;
    submit.textContent = t("Подключение…", "Connecting…");
    try {
      const data = Object.fromEntries(new FormData(f));
      for (const input of f.querySelectorAll("input")) {
        if (input.type === "checkbox") data[input.name] = input.checked;
        if (input.type === "number") data[input.name] = input.valueAsNumber;
      }
      const result = await (typeof op === "function"
        ? op(data)
        : api(op, data));
      if (done) await done(result);
      else {
        await refresh();
        notify(t("Готово", "Done"));
      }
    } catch (e) {
      notify(errorText(e), true);
    } finally {
      busy = submit.disabled = false;
      submit.textContent = title;
    }
  };
  return f;
}
const go = (path = "/account") => location.assign(path);
const save = t("Сохранить", "Save");
const sign = t("Войти", "Sign in");
const register = t("Создать KK Account", "Create KK Account");
const forgot = t("Забыли пароль?", "Forgot password?");
const confirmText = t("Подтвердить", "Confirm");
function telegram(linking) {
  const prefix = linking ? "telegram/link/" : "telegram/login/";
  const holder = block();
  holder.append(
    form(
      prefix + "start",
      linking
        ? t("Привязать Telegram", "Link Telegram")
        : t("Войти через Telegram", "Continue with Telegram"),
      linking ? [pass()] : [],
      (r) => {
        const url = new URL(r.url);
        if (url.origin !== "https://t.me") throw new Error();
        const open = link(
          url.href,
          t("Открыть Telegram", "Open Telegram"),
          "button primary",
        );
        open.target = "_blank";
        open.rel = "noopener noreferrer";
        const finish = async (confirm) =>
          api(prefix + "finish", { secret: r.secret, confirm });
        function next(result) {
          if (result.pending)
            return notify(
              t(
                "Сначала подтвердите код в боте.",
                "Confirm the code in Telegram first.",
              ),
            );
          if (!result.csrf && result.telegram)
            holder.replaceChildren(
              p("Telegram · " + result.telegram),
              form(
                () => finish(true),
                confirmText,
                [],
                () => (pendingCode ? refresh() : go()),
              ),
            );
          else
            go(
              [
                "pair",
                "admin",
                "activate",
                "security",
                "stats",
                "devices",
              ].includes(route)
                ? "/" + route
                : "/account",
            );
        }
        holder.replaceChildren(
          p(
            t(
              "Сравните код с кодом в боте.",
              "Match this code with the one in the bot.",
            ),
          ),
          tag(r.code),
          open,
          form(() => finish(false), t("Продолжить", "Continue"), [], next),
        );
      },
      "",
    ),
  );
  return holder;
}
function auth() {
  const panel = el("article", {}, el("div", { class: "brand" }, "KARTA"));
  const heading = (text) => panel.append(el("h1", {}, text));
  const email = field("email", t("Электронная почта", "Email"), "email", "", {
    autocomplete: "email",
  });
  const sent = () =>
    panel.replaceChildren(
      tag("KK Account"),
      el("h2", {}, t("Проверьте почту", "Check your inbox")),
      p(
        t(
          "Если запрос принят, откройте ссылку из письма в течение 15 минут.",
          "If eligible, follow the link in your email within 15 minutes.",
        ),
      ),
      link("/login", sign),
    );
  if (token) {
    const reset = route === "recover";
    heading(
      reset
        ? t("Сброс пароля", "Reset password")
        : t("Подтвердите почту", "Verify email"),
    );
    if (reset)
      panel.append(
        p(
          t(
            "Будут отключены все устройства и Telegram.",
            "All devices and Telegram will be disconnected.",
          ),
        ),
      );
    panel.append(
      form(
        (data) =>
          api(reset ? "recover/finish" : "register/finish", { ...data, token }),
        confirmText,
        reset ? [pass("password", true)] : [
          select("avatar", t("Аватар", "Avatar"),
            [["", "—"], ...Object.entries(/*KK_AVATARS*/{}).map(([id, [name]]) => [id, name])]),
          pass("password", true),
        ],
        () => go(reset ? "/login" : "/account"),
      ),
    );
  } else if (route === "register" || user?.state === "bootstrap") {
    heading(user ? t("Завершить регистрацию", "Finish setup") : register);
    panel.append(
      p(
        t(
          "Пароль задаётся после подтверждения почты.",
          "Set a password after verifying your email.",
        ),
      ),
      form(
        "register/start",
        t("Отправить ссылку", "Send link"),
        [
          field("username", t("Имя пользователя", "Username"), "text", "", {
            autocomplete: "username",
            pattern: "[a-zA-Z0-9_]{3,30}",
            placeholder: "KonturnayaKarta",
          }),
          email,
          details(
            t("Условия и приватность", "Terms & privacy"),
            p(
              t(
                "Тестовый сервис. Подключайте только свои устройства. Для входа храним почту, хеш пароля и данные сеансов. Telegram подключается отдельно. Для каждого профиля доступен только последний тестовый отчёт. Удаление аккаунта доступно в разделе безопасности.",
                "Test service. Connect only your own devices. We store email, password hash and session data for sign-in. Telegram is optional. Only the latest test report is available per profile. Delete your account under Security.",
              ),
            ),
          ),
          row(
            link("/terms", t("Условия", "Terms")),
            link("/privacy", t("Приватность", "Privacy")),
          ),
          check(
            "consent",
            t(
              "Принимаю условия использования и политику приватности",
              "I accept the terms and privacy policy",
            ),
            false,
            true,
          ),
        ],
        sent,
      ),
      user
        ? form("logout", t("Выйти", "Sign out"), [], () => go("/login"), "")
        : link("/login", sign),
    );
  } else if (route === "recover") {
    heading(t("Вернуть доступ", "Recover access"));
    panel.append(
      form("recover/start", t("Отправить ссылку", "Send link"), [email], sent),
      link("/login", sign),
    );
  } else {
    heading(
      route === "pair"
        ? t("Вход в KARTA", "Sign in to KARTA")
        : t("С возвращением", "Welcome back"),
    );
    panel.append(
      form(
        (d) => api("login", pendingCode ? { ...d, user_code: pendingCode } : d),
        sign,
        [
          field(
            "login",
            t("Имя пользователя или почта", "Username or email"),
            "text",
            "",
            { autocomplete: "username" },
          ),
          pass(),
          check(
            "remember",
            t("Запомнить этот браузер", "Remember this browser"),
          ),
        ],
        async (result) => {
          if (pendingCode) {
            pairTicket = result.pair_ticket;
            await refresh();
            return;
          }
          go(
            [
              "pair",
              "admin",
              "activate",
              "security",
              "stats",
              "devices",
            ].includes(route)
              ? "/" + route
              : "/account",
          );
        },
      ),
      telegram(false),
      row(link("/recover", forgot), link("/register", register)),
    );
  }
  return el(
    "div",
    { class: "auth" + (route === "home" ? " landing" : "") },
    el(
      "div",
      { class: "hero" },
      tag("Konturnaya Karta"),
      el(
        "h1",
        {},
        route === "pair"
          ? t("Подключите устройство", "Connect your device")
          : t("Один аккаунт для KARTA", "One account for KARTA"),
      ),
      p(
        route === "pair"
          ? t(
              "Войдите в KK Account, сверьте код с экраном KARTA и выберите игровой профиль.",
              "Sign in to KK Account, match the code in KARTA and choose a game profile.",
            )
          : t(
              "Управляйте профилями, подключайте устройства и проверяйте последний отчёт.",
              "Manage profiles, connect devices and review your latest report.",
            ),
      ),
      terrain(),
    ),
    panel,
  );
}
const sections = {
  account: [
    t("Аккаунт", "Account"),
    "M16 8a4 4 0 1 1-8 0a4 4 0 1 1 8 0M4 21q0-12 16-4v4H4",
  ],
  license: [t("Лицензия", "License"), "M2 5h20v14H2zM2 10h20M6 15h3"],
  profiles: [
    t("Профили", "Profiles"),
    "M2 3h8v8H2zM14 3h8v8h-8zM2 15h8v7H2zM18 15v7M14 18h8",
  ],
  devices: [t("Устройства", "Devices"), "M2 4h20v13H2zM12 17v4M7 21h10"],
  stats: ["Statistics", "M4 20v-6M12 20V4M20 20V9"],
  security: [
    t("Безопасность", "Security"),
    "M12 2l9 4v5q0 7-9 11Q3 18 3 11V6Z M8 12l3 3 5-6",
  ],
  settings: [
    t("Настройки", "Settings"),
    "M2 7h5m5 0h10M2 17h11m5 0h4M12 7a2.5 2.5 0 1 1-5 0a2.5 2.5 0 1 1 5 0M18 17a2.5 2.5 0 1 1-5 0a2.5 2.5 0 1 1 5 0",
  ],
  admin: [
    t("Управление", "Administration"),
    "M5 10h14v11H5zM8 10V6a4 4 0 1 1 8 0v4",
  ],
};
const activate = t("Активировать ключ", "Activate key");
const connect = t("Подключить устройство", "Connect device");
const remove = t("Отключить", "Disconnect");
const last = t("Последняя связь", "Last seen");
const created = t("Создано", "Created");
const nameLabel = t("Название", "Name");
const profileLabel = t("Профиль", "Profile");
const signOut = () => go("/login");
const featureLabels = {
  stats: "Statistics",
  diagnostics: "Disconnect Diagnostics",
  dashboard: "Dashboard",
  cloud_publish: "Cloud Configs",
  studio: "KK Studio",
};
const roleLabels = { owner: "Owner", admin: "Admin", moderator: "Moderator", user: t("Пользователь", "Member") };
const featureName = (key) => featureLabels[key] || key;
const smallNote = (text) => el("small", { class: "muted" }, text);
const roleChip = (role) => el("span", { class: "role-chip role-" + role }, roleLabels[role] || roleLabels.user);
function connectDevice(pane) {
  const title = t("Подключить устройство", "Connect device");
  const manage = () =>
    row(
      link("/profiles", sections.profiles[0]),
      link("/license", sections.license[0]),
    );
  const prompt = () => {
    pairTicket = null;
    pendingCode = "";
    pane.replaceChildren(
      card(
        title,
        p(
          t(
            "Выберите «Код устройства» в KARTA и введите код с экрана.",
            "Choose Device Code in KARTA and enter the code shown there.",
          ),
        ),
        form(
          async (d) => inspect(d.user_code),
          t("Проверить код", "Check code"),
          [
            field("user_code", t("Код устройства", "Device code"), "text", "", {
              autocomplete: "off",
              maxlength: 11,
              placeholder: "XXXXX-XXXXX",
              autocapitalize: "characters",
            }),
          ],
          () => {},
        ),
      ),
    );
  };
  async function inspect(code) {
    code = code.trim().toUpperCase().replaceAll("-", "");
    const r = await api("pair/inspect", {
      user_code: code, continue_session: !pairTicket || code !== pendingCode,
    });
    if (!pane.isConnected) return;
    if (code !== pendingCode) pairTicket = null;
    pairTicket = r.pair_ticket || pairTicket;
    pendingCode = code;
    const comparison = el(
      "div",
      { class: "match" },
      tag(t("Сверьте код с KARTA", "Match the code in KARTA")),
      el("strong", {}, code.slice(0, 5) + "  " + code.slice(5)),
      p(
        t(
          "Подтверждайте только своё устройство. Если код отличается, отклоните запрос.",
          "Approve only your own device. Decline if the code differs.",
        ),
      ),
    );
    if (!(r.native ? r.target.pid : r.profiles.length) && !r.free) {
      pane.replaceChildren(
        card(
          title,
          comparison,
          p(
            t(
              "Нет доступных профилей или свободных мест.",
              "No active profiles or free slots.",
            ),
          ),
          manage(),
        ),
      );
      return;
    }
    const options = r.profiles.map((x) => [x.pid, x.name]);
    if (r.free)
      options.push(["new", t("+ Создать профиль", "+ Create profile")]);
    const profile = select("pid", profileLabel, options);
    const selector = profile.querySelector("select");
    if (options.length === 1 && selector.value === "new") profile.hidden = true;
    const extra = block();
    function draw() {
      extra.replaceChildren();
      if (selector.value === "new")
        extra.append(
          field(
            "new_profile",
            t("Название профиля", "Profile name"),
            "text",
            "",
            { maxlength: 48, placeholder: "Aurora" },
          ),
          field(
            "roblox",
            t("Roblox ID · необязательно", "Roblox ID · optional"),
            "text",
            "",
            {
              required: false,
              inputmode: "numeric",
              pattern: "[1-9][0-9]{0,19}",
            },
          ),
        );
      extra.hidden = !extra.childNodes.length;
    }
    selector.onchange = draw;
    draw();
    const password = block();
    if (!pairTicket) password.append(pass());
    else password.hidden = true;
    async function decide(d, approve) {
      const choice =
        d.pid === "new"
          ? { new_profile: d.new_profile, roblox: d.roblox }
          : { pid: d.pid };
      try {
        await api("pair/decision", {
          user_code: code,
          approve,
          ...(approve ? (r.native ? {target: r.target.name, ...(d.group?.startsWith("replace:")
            ? { replace: d.group.slice(8) }
            : { group: d.group === "new" ? undefined : d.group }), bind: r.target.bind ? r.target.pid : undefined} : { ...choice, name: d.name }) : {}),
          ...(pairTicket
            ? { pair_ticket: pairTicket }
            : { password: d.password }),
        });
      } catch (e) {
        if (e.message === "confirm_password") {
          pairTicket = null;
          await inspect(code);
          return;
        }
        if (e.message === "limit") await inspect(code);
        throw e;
      }
      pendingCode = "";
      pairTicket = null;
      pane.replaceChildren(
        card(
          approve
            ? t("Устройство подтверждено", "Device approved")
            : t("Запрос отклонён", "Request declined"),
          p(
            approve
              ? t(
                  "Вернитесь в KARTA. Подключение продолжится автоматически.",
                  "Return to KARTA. Connection continues automatically.",
                )
              : t("Доступ не выдан.", "No access granted."),
          ),
          link("/devices", sections.devices[0], "button primary"),
        ),
      );
    }
    const confirm = form(
      (d) => decide(d, true),
      t("Продолжить как @", "Continue as @") + user.username,
      r.native ? [
        el("strong", {}, r.native.display + " · @" + r.native.username),
        smallNote("Roblox ID · " + r.native.roblox + "　/　" + r.name),
        p((r.target.bind ? t("Привязать Roblox к профилю", "Link Roblox to profile") : profileLabel)
          + " · " + r.target.name),
        ...(Object.keys(r.groups || {}).length ? [
          select("group", t("Устройство", "Device"), [
            ["new", t("Новое устройство", "New device"), true],
            ...Object.entries(r.replacements || {}).map(([id, session]) => [
              "replace:" + id,
              t("Заменить сеанс", "Replace session") + " · " + session.name + " · " +
                new Date(session.seen * 1000).toLocaleString() + " · " + id.slice(-6),
            ]),
            ...Object.entries(r.groups).map(([id, name]) => [id, name + " · " + id.slice(1,7)]),
          ]),
        ] : []),
        password,
      ] : [
        profile,
        extra,
        field("name", t("Название устройства", "Device name"), "text", r.name, {
          maxlength: 48,
        }),
        password,
      ],
      () => {},
    );
    const decline = button(
      t("Отклонить", "Decline"),
      async () => {
        if (busy) return;
        const input = password.querySelector("input");
        if (input && !input.reportValidity()) return;
        busy = decline.disabled = true;
        try {
          await decide({ password: input?.value }, false);
        } catch (e) {
          notify(errorText(e), true);
        } finally {
          busy = decline.disabled = false;
        }
      },
      "danger",
    );
    const context = block(
      tag("@" + user.username + "  /  KK " + user.kkid),
      comparison,
      row(
        tag(
          r.free
            ? t("Свободных мест · ", "Free slots · ") + r.free
            : t("Все места заняты", "All slots used"),
        ),
        link("/license", sections.license[0]),
      ),
      p(
        r.target?.pid
          ? t("Используем ваш профиль без дополнительного места.", "Your existing profile needs no extra slot.")
          : r.free
          ? t(
              "Новый профиль займёт одно место в лицензии.",
              "Creating a profile uses one license slot.",
            )
          : t(
              "Выберите существующий профиль. Дополнительное место не потребуется.",
              "Choose an existing profile. No extra slot is needed.",
            ),
      ),
      p(
        r.scopes.length
          ? t(
              "Устройство сможет читать настройки и отправлять статистику и уведомления.",
              "The device can read settings and send statistics and alerts.",
            )
          : t(
              "Только доступ к аккаунту без статистики.",
              "Account connection only. Statistics unavailable.",
            ),
      ),
    );
    pane.replaceChildren(
      el("div", { class: r.native ? "pair-grid native-pair" : "pair-grid" }, context, card(title, confirm, decline)),
    );
  }
  if (user.license.status !== "active") {
    pane.replaceChildren(
      card(
        title,
        p(
          t(
            "Для подключения нужна действующая лицензия.",
            "An active license is required to connect.",
          ),
        ),
        link("/license", sections.license[0], "button primary"),
      ),
    );
  } else if (pendingCode) {
    pane.replaceChildren(
      card(title, p(t("Проверяем устройство…", "Checking device…"))),
    );
    inspect(pendingCode).catch((e) => {
      pane.replaceChildren(
        card(
          title,
          p(errorText(e)),
          button(t("Ввести код", "Enter code"), prompt),
          manage(),
        ),
      );
    });
  } else prompt();
}

function cabinet() {
  const u = user,
    l = u.license;
  const active = u.profiles.filter((x) => x.active);
  const slots = active.length + " / " + l.slots;
  const role = ["owner", "admin", "moderator"].includes(u.role);
  const page =
    sections[route] || ["pair", "activate"].includes(route) ? route : "account";
  const nav = el(
    "nav",
    {},
    ...Object.entries(sections)
      .filter(([id]) => id !== "admin" || role)
      .map(([id, [label, path]]) =>
        el(
          "a",
          { href: "/" + id, "aria-current": page === id ? "page" : false },
          icon(path),
          label,
        ),
      ),
  );
  const pane = block(
    el("h1", {}, sections[page]?.[0] || (page === "pair" ? connect : activate)),
  );
  const info = (key, value) => row(p(key), el("strong", {}, value || "—"));
  const status =
    {
      none: t("Нет лицензии", "No license"),
      active: t("Активна", "Active"),
      expired: t("Истекла", "Expired"),
      revoked: t("Отозвана", "Revoked"),
    }[l.status] || l.status;
  const licenseTerm = l.status === "none"
    ? "—"
    : l.ends === null
      ? "Lifetime"
      : date(l.ends);
  const profileLink = link(
    "/profiles",
    t("Настроить профили", "Manage profiles"),
  );
  if (page === "account") {
    pane.replaceChildren(
      el(
        "div",
        { class: "banner" },
        terrain(),
        tag("KK ID · " + u.kkid),
        el("h1", {}, u.display || u.username),
        p("@" + u.username),
        el("div", { class: "identity-chips" },
          roleChip(u.role),
          ...u.badges.map((badge) => el("span", { class: "member-chip" }, badge)),
        ),
      ),
      card(
        sections.license[0],
        el("div", { class: "row" }, p(t("Статус", "Status")),
          el("span", { class: "license-state state-" + l.status }, status)),
        el("div", { class: "row" }, p(t("Срок действия", "Validity")),
          el("strong", { class: l.ends === null && l.status !== "none" ? "lifetime" : "" }, licenseTerm)),
        info(sections.profiles[0], slots),
        el("progress", { class: "slot-track",
          "aria-label": t("Использованные профили", "Profiles in use"),
          max: Math.max(l.slots, 1),
          value: Math.min(active.length, Math.max(l.slots, 1)) }),
        row(
          link("/license", t("Подробнее", "Details")),
          l.status === "active"
            ? link("/pair", connect, "button primary")
            : link("/activate", activate, "button primary"),
        ),
      ),
      card(
        t("Способы входа", "Sign-in methods"),
        info("Email", u.email),
        info("Telegram", u.telegram),
        link("/security", sections.security[0]),
      ),
      form("logout", t("Выйти", "Sign out"), [], signOut, ""),
    );
  } else if (page === "license") {
    pane.append(
      card(
        status,
        info(t("Срок действия", "Validity"), licenseTerm),
        info(sections.profiles[0], slots),
        el("div", { class: "stack feature-summary" },
          p(t("Доступные права", "Entitlements")),
          l.features.length
            ? el("div", { class: "identity-chips" }, ...l.features.map((f) =>
              el("span", { class: "member-chip" }, featureName(f))))
            : p("—"),
          smallNote(t("Права на будущие функции не означают, что они уже запущены.", "Entitlements to upcoming features do not mean they are live yet.")),
        ),
        profileLink,
      ),
      link("/activate", activate, "button primary"),
    );
    if (l.status === "none")
      pane.append(
        form(
          "trial",
          t("Запросить пробный период", "Request trial"),
          [
            p(
              t(
                "Доступ зависит от условий пробного периода.",
                "Availability depends on trial eligibility.",
              ),
            ),
          ],
          null,
          "",
        ),
      );
  } else if (page === "activate") {
    pane.append(
      card(
        "KK",
        form(
          "activate",
          activate,
          [
            field("key", t("Ключ лицензии", "License key"), "text", "", {
              autocomplete: "off",
              placeholder: "KK-…",
            }),
          ],
          () => go("/license"),
        ),
      ),
    );
  } else if (page === "profiles") {
    pane.append(
      card(
        slots,
        u.profiles.length
          ? form(
              (d) =>
                api("assign", { pids: Object.keys(d).filter((k) => d[k]) }),
              save,
              [
                p(
                  t(
                    "Снятие отметки отключит устройства профиля.",
                    "Unchecking a profile disconnects its devices.",
                  ),
                ),
                ...u.profiles.map((x) =>
                  check(
                    x.pid,
                    x.name + (x.roblox ? " · " + x.roblox : ""),
                    x.active,
                  ),
                ),
              ],
            )
          : p(
              t(
                "Добавьте профиль в пределах лицензии.",
                "Add a profile within your license limit.",
              ),
            ),
      ),
      card(
        t("Новый профиль", "New profile"),
        form("profiles", t("Добавить", "Add"), [
          field("name", nameLabel),
          field(
            "roblox",
            t(
              "Заявленный Roblox ID · необязательно",
              "Claimed Roblox ID · optional",
            ),
            "text",
            "",
            {
              required: false,
              inputmode: "numeric",
              pattern: "[1-9][0-9]{0,19}",
            },
          ),
        ]),
      ),
      ...u.profiles.map((x) =>
        card(
          x.name + (x.active ? "  ·  " + t("активен", "active") : ""),
          details(
            t("Переименовать профиль", "Rename profile"),
            form(
              (d) =>
                api("profiles/edit", {
                  pid: x.pid,
                  name: d.name,
                  roblox: d.roblox,
                }),
              save,
              [
                field(
                  "name",
                  t("Название профиля", "Profile name"),
                  "text",
                  x.name,
                ),
                field(
                  "roblox",
                  t(
                    "Заявленный Roblox ID · необязательно",
                    "Claimed Roblox ID · optional",
                  ),
                  "text",
                  x.roblox || "",
                  {
                    required: false,
                    inputmode: "numeric",
                    pattern: "[1-9][0-9]{0,19}",
                  },
                ),
              ],
            ),
          ),
          details(
            t("Удалить профиль", "Delete profile"),
            form(
              (d) =>
                api("profiles/delete", {
                  pid: x.pid,
                  confirm: d.confirm === true,
                }),
              t("Удалить профиль", "Delete profile"),
              [
                p(
                  t(
                    "Устройства профиля будут отключены, его последний отчёт и настройки удалены. Действие необратимо.",
                    "The profile's devices are disconnected and its latest report and settings are removed. This cannot be undone.",
                  ),
                ),
                check(
                  "confirm",
                  t("Подтверждаю удаление", "Confirm deletion"),
                  false,
                  true,
                ),
              ],
              null,
              "danger",
            ),
          ),
        ),
      ),
    );
  } else if (page === "devices") {
    pane.append(link("/pair", connect, "button primary"));
    if (!u.devices.length)
      pane.append(
        p(
          t(
            "Пока нет подключений. Получите код в клиенте KARTA.",
            "No connections yet. Get a code in the KARTA client.",
          ),
        ),
      );
    for (const x of u.devices)
      pane.append(
        card(
          x.name + (x.group && x.group !== x.did ? " · " + x.group.slice(1,7) : ""),
          info(t("Сеанс", "Session"), x.did.slice(-8)),
          info(profileLabel, u.profiles.find((y) => y.pid === x.pid)?.name),
          info(created, date(x.created)),
          info(last, date(x.seen)),
          info(t("До", "Until"), date(x.expires)),
          form((d) => api("devices/edit", { did: x.did, name: d.name }),
            t("Переименовать", "Rename"),
            [field("name", t("Название устройства", "Device name"), "text", x.name, {maxlength: 48})]),
          form(() => api("revoke", { did: x.did }), remove, [], null, "danger"),
        ),
      );
  } else if (page === "pair") {
    connectDevice(pane);
    return el(
      "div",
      { class: "pair-flow" },
      pane,
      link("/account", t("Вернуться в кабинет", "Back to account")),
    );
  } else if (page === "security") {
    pane.append(
      card(
        "Telegram",
        u.telegram
          ? form(
              "telegram/unlink",
              remove,
              [p(u.telegram), pass()],
              signOut,
              "danger",
            )
          : telegram(true),
      ),
      card(
        t("Пароль", "Password"),
        form("password", save, [pass(), pass("new_password", true)], signOut),
      ),
      card(
        t("Сеансы", "Sessions"),
        ...u.sessions.map((s) =>
          row(
            block(
              s.current ? t("Этот браузер", "This browser") : date(s.created),
              p(date(s.seen)),
            ),
            form(
              () => api("sessions/revoke", { sid: s.sid }),
              remove,
              [],
              s.current ? signOut : null,
              "",
            ),
          ),
        ),
        details(
          t("Выйти везде", "Sign out everywhere"),
          form("logout-all", confirmText, [pass()], signOut, "danger"),
        ),
      ),
      details(
        t("Удалить аккаунт", "Delete account"),
        form(
          "deletion",
          t("Удалить", "Delete"),
          [
            pass(),
            check(
              "confirm",
              t(
                "Подтверждаю необратимое удаление",
                "Confirm permanent deletion",
              ),
              false,
              true,
            ),
          ],
          signOut,
          "danger",
        ),
      ),
    );
  } else if (page === "settings") {
    pane.append(
      card(
        "@" + u.username,
        form(
          "settings",
          save,
          [
            field(
              "display",
              t("Отображаемое имя", "Display name"),
              "text",
              u.display || u.username,
            ),
            field("avatar", t("Аватар", "Avatar"), "text", u.avatar || "", {
              required: false,
            }),
            field("bio", t("О себе", "Bio"), "text", u.bio || "", {
              required: false,
            }),
            select("lang", t("Язык", "Language"), [
              ["ru", "Русский", u.lang === "ru"],
              ["en", "English", u.lang === "en"],
            ]),
            field("tz", t("Часовой пояс", "Time zone"), "text", u.tz || "UTC"),
            check(
              "public",
              t("Разрешить публичный профиль", "Allow a public profile"),
              u.public,
            ),
          ],
          async () => {
            user = await api("me");
            localStorage.setItem("kk-lang", user.lang);
            location.reload();
          },
        ),
      ),
    );
  } else if (page === "stats") {
    pane.append(
      p(
        t(
          "Синтетические данные. Хранится только последний отчёт.",
          "Synthetic data. Only the latest report is retained.",
        ),
      ),
    );
    if (!active.length) pane.append(profileLink);
    for (const { pid, name } of active) {
      const holder = card(name, p(t("Загрузка…", "Loading…")));
      pane.append(holder);
      api("stats", { pid })
        .then((s) => {
          const m = s.summary;
          holder.lastChild.remove();
          holder.append(
            info(last, date(s.last_seen)),
            m
              ? block(
                  info(t("Баланс", "Balance"), String(m.balance)),
                  info(t("Изменение", "Net"), String(m.net)),
                  info(t("Доставка", "Delivery"), s.status),
                  details(t("Последний отчёт", "Latest report"), records(m)),
                )
              : p(t("Отчётов пока нет.", "No reports yet.")),
            form(
              (d) => api("stats/configure", { ...d, pid, rev: s.rev }),
              save,
              [
                check("upload", t("Приём отчётов", "Accept reports"), s.upload),
                p(
                  t(
                    "Отключение удаляет последний отчёт.",
                    "Turning off uploads deletes the latest report.",
                  ),
                ),
                check(
                  "auto",
                  t("Отправлять в Telegram", "Send to Telegram"),
                  s.auto,
                ),
              ],
            ),
          );
        })
        .catch((e) => (holder.lastChild.textContent = errorText(e)));
    }
  } else if (page === "admin" && role) admin(pane);
  return el("div", { class: "cabinet" }, nav, pane);
}
const licensePresets = {
  beta_tester: {
    label: "Beta Tester",
    days: 30,
    slots: 3,
    uses: 1,
    valid: 30,
    features: ["stats", "diagnostics"],
    badge: "Beta Tester",
  },
  standard: {
    label: "Standard",
    days: 30,
    slots: 1,
    uses: 1,
    valid: 30,
    features: [],
    badge: "",
  },
  lifetime: {
    label: "Lifetime",
    days: 0,
    slots: 1,
    uses: 1,
    valid: 30,
    features: [],
    badge: "",
  },
  custom: { label: "Custom" },
};
const csvCell = (value) => '"' + String(value ?? "").replaceAll('"', '""') + '"';
function downloadText(name, text, type) {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const link = el("a", { href: url, download: name });
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
function admin(pane) {
  const labels = {
    search: t("Найти пользователя", "Search users"),
    overview: t("Закрытая бета", "Closed beta overview"),
    health: t("Состояние сервиса", "Service health"),
    audit: t("Журнал действий", "Audit log"),
    block: t("Заблокировать", "Block"),
    unblock: t("Разблокировать", "Unblock"),
    grant: t("Выдать лицензию", "Grant license"),
    extend: t("Продлить", "Extend"),
    revoke: t("Отозвать лицензию", "Revoke license"),
    restore: t("Восстановить", "Restore"),
    limit: t("Лимит профилей", "Profile limit"),
    features: t("Права", "Features"),
    keys: t("Создать ключи", "Generate keys"),
    list_keys: t("Список ключей", "List keys"),
    revoke_key: t("Отозвать ключ", "Revoke key"),
    trial: t("Условия пробного периода", "Trial settings"),
    give_trial: t("Выдать пробную лицензию", "Grant trial"),
    device: t("Отозвать устройство", "Revoke device"),
    suspend: t("Отключить профиль", "Suspend profile"),
    badge: t("Выдать значок", "Add badge"),
    unbadge: t("Снять значок", "Remove badge"),
    role: t("Изменить роль", "Change role"),
  };
  const fields = {
    search: "target",
    overview: "",
    health: "",
    audit: "",
    block: "target",
    unblock: "target",
    grant: "target days slots features badge comment rev replace",
    extend: "target days rev",
    revoke: "target rev",
    restore: "target rev days features",
    limit: "target slots rev",
    features: "target features rev",
    keys: "days slots features count uses valid comment badge",
    list_keys: "",
    revoke_key: "id",
    trial: "enabled days slots features condition",
    give_trial: "target",
    device: "target did",
    suspend: "target pid",
    badge: "target badge",
    unbadge: "target badge",
    role: "target role",
  };
  const titles = {
    target: t("Имя, KK ID или UID", "Username, KK ID or UID"),
    days: t("Дни · 0 для бессрочной выдачи", "Days · 0 for lifetime grants"),
    slots: labels.limit,
    count: t("Количество", "Count"),
    uses: t("Активаций", "Activations"),
    valid: t("Дней на активацию", "Activation window in days"),
    rev: t("Ревизия", "Revision"),
    comment: t("Комментарий", "Comment"),
    badge: t("Значок", "Badge"),
    replace: t("Явно заменить существующую лицензию", "Explicitly replace the existing license"),
    features: t("Права через запятую", "Comma-separated features"),
    pid: "Profile ID",
    did: "Device ID",
    id: "Key ID",
  };
  const choice = select(
    "action",
    t("Действие", "Action"),
    Object.entries(labels).filter(
      ([a]) =>
        user.role === "owner" ||
        (a !== "role" &&
          (user.role !== "moderator" || ["health", "search"].includes(a))),
    ),
  );
  const box = block(),
    output = block();
  pane.append(card("KK Admin", roleChip(user.role), choice, box), output);
  const authFields = () => [
    pass(),
    field("otp", "TOTP", "text", "", {
      inputmode: "numeric",
      autocomplete: "one-time-code",
    }),
    check("confirm", t("Подтверждаю действие", "Confirm action"), false, true),
  ];
  let selected = null,
    selectedKey = null;
  function quick(action, target = null, key = null) {
    selected = target;
    selectedKey = key;
    const picker = choice.querySelector("select");
    picker.disabled = false;
    picker.value = action;
    rebuild();
    box.scrollIntoView({ block: "nearest" });
  }
  async function copyText(text) {
    try {
      await navigator.clipboard.writeText(text);
      notify(t("Скопировано", "Copied"));
    } catch {
      notify(
        t(
          "Скопируйте выделенный текст вручную.",
          "Select the text and copy it manually.",
        ),
        true,
      );
    }
  }
  function userActions(u) {
    if (!u.uid || !["owner", "admin"].includes(user.role)) return null;
    const items = [[labels.grant, "grant"]];
    const status = u.license?.status || "none";
    if (status === "active") {
      items.push([labels.extend, "extend"]);
      items.push([labels.limit, "limit"]);
      items.push([labels.revoke, "revoke"]);
    } else if (status === "revoked") {
      items.push([labels.restore, "restore"]);
    }
    items.push([labels.badge, "badge"]);
    items.push([u.state === "blocked" ? labels.unblock : labels.block,
      u.state === "blocked" ? "unblock" : "block"]);
    return row(
      ...items.map(([text, action]) =>
        button(text, () => quick(action, u)),
      ),
    );
  }
  function userCards(users) {
    if (!users.length) return card(t("Аккаунты", "Accounts"), p(t("Нет записей", "No entries")));
    return block(
      ...users.map((u) => {
        const data = { ...u };
        return card(
          (u.username || "—") +
            (u.kkid ? "  ·  KK " + u.kkid : ""),
          records(data),
          userActions(u),
        );
      }),
    );
  }
  function overviewCard(result) {
    return block(
      card(t("Закрытая бета", "Closed beta"), records(result.counts)),
      userCards(result.testers || []),
      link("/admin", t("Закрыть", "Close")),
    );
  }
  function keyBatchCard(result) {
    const meta = {
      badge: result.badge || "—",
      days: result.days,
      slots: result.slots,
      activations: result.uses,
      activation_window_days: result.valid,
      batch: result.batch,
      comment: result.comment || "",
    };
    const list = el("div", { class: "stack" });
    for (const key of result.keys) {
      list.append(
        row(
          el("code", {}, key),
          button(t("Копировать", "Copy"), () => copyText(key)),
        ),
      );
    }
    const text = result.keys.join("\n");
    const csv = [
      "license_key,badge,days,slots,activations,activation_window_days,comment,batch",
      ...result.keys.map((key) =>
        [
          key,
          result.badge,
          result.days,
          result.slots,
          result.uses,
          result.valid,
          result.comment,
          result.batch,
        ]
          .map(csvCell)
          .join(","),
      ),
    ].join("\n");
    return card(
      t("Сохраните ключи сейчас", "Save these keys now"),
      p(
        t(
          "Полные ключи показываются один раз. В базе и журнале остаются только SHA-256 и последние 4 символа.",
          "Full keys are displayed only once. The database and audit log keep only SHA-256 and the last four characters.",
        ),
      ),
      records(meta),
      list,
      row(
        button(t("Копировать все", "Copy all"), () => copyText(text)),
        button(t("Скачать TXT", "Download TXT"), () =>
          downloadText("KK-beta-keys.txt", text + "\n", "text/plain"),
        ),
        button(t("Скачать CSV", "Download CSV"), () =>
          downloadText("KK-beta-keys.csv", csv + "\n", "text/csv"),
        ),
      ),
      link("/admin", t("Следующее действие", "Next action")),
    );
  }
  function keyList(keys) {
    if (!keys.length)
      return card(t("Ключи", "Keys"), p(t("Нет записей", "No entries")));
    const wrap = block();
    for (const key of keys) {
      const summary = {
        mask: key.mask,
        status: key.status,
        badge: key.badge || "—",
        batch: key.batch,
        comment: key.comment,
        days: key.days,
        slots: key.slots,
        activations: key.activated + " / " + key.uses,
        expires: key.expires,
      };
      const children = [records(summary)];
      if (key.history?.length) {
        children.push(
          details(
            t("Активации", "Activations"),
            records(
              key.history.map((x) => ({
                at: x.at,
                account: x.account
                  ? [x.account.username, "KK " + x.account.kkid, x.account.uid].join(" · ")
                  : x.subject,
              })),
            ),
          ),
        );
      }
      children.push(
        smallNote(
          t(
            "Отзыв ключа запрещает новые активации. Выданную лицензию отзывайте через действия с аккаунтом.",
            "Revoking a key blocks future activations. Revoke an issued license through account actions.",
          ),
        ),
      );
      if (!key.revoked)
        children.push(
          button(t("Отозвать ключ", "Revoke key"), () =>
            quick("revoke_key", null, key),
          ),
        );
      wrap.append(card(key.mask, ...children));
    }
    return block(wrap, link("/admin", t("Следующее действие", "Next action")));
  }
  function done(result) {
    box.replaceChildren();
    choice.querySelector("select").disabled = true;
    if (result.keys?.length && typeof result.keys[0] === "string") {
      output.replaceChildren(keyBatchCard(result));
      return;
    }
    if (result.users) {
      output.replaceChildren(
        userCards(result.users),
        link("/admin", t("Следующее действие", "Next action")),
      );
      return;
    }
    if (result.testers) {
      output.replaceChildren(overviewCard(result));
      return;
    }
    if (result.keys) {
      output.replaceChildren(keyList(result.keys));
      return;
    }
    output.replaceChildren(
      card(
        t("Результат", "Result"),
        records(result),
        link("/admin", t("Следующее действие", "Next action")),
      ),
    );
  }
  function rebuild() {
    const action = choice.querySelector("select").value;
    const readOnly = ["health", "audit", "search", "list_keys", "overview"].includes(action);
    const presetAction = ["keys", "grant"].includes(action);
    const numeric = {
      rev: selected?.license?.rev ?? 0,
      uses: 1,
      count: 1,
      days: ["keys", "grant", "extend", "restore"].includes(action) ? 30 : "",
      slots:
        action === "limit"
          ? selected?.license?.slots ?? 1
          : presetAction
            ? 1
            : "",
      valid: action === "keys" ? 30 : "",
    };
    const inputs = fields[action]
      .split(" ")
      .filter(Boolean)
      .map((k) => {
        if (k === "enabled") return check(k, t("Включить", "Enable"));
        if (k === "replace")
          return check(
            k,
            titles[k],
            false,
            !!(selected?.license && selected.license.status !== "none"),
          );
        if (k === "features")
          return el("fieldset", { class: "feature-picker" },
            el("legend", {}, t("Доступные права", "Entitlements")),
            ...Object.entries(featureLabels).map(([id, label]) =>
              check("feature_" + id, label, false)),
            smallNote(t("Выбирайте только необходимые права.", "Select only the needed entitlements.")),
          );
        if (k === "role" || k === "condition")
          return select(
            k,
            k,
            (k === "role"
              ? ["user", "moderator", "admin"]
              : ["any", "telegram", "manual"]
            ).map((v) => [v, v]),
          );
        if (["days", "slots", "count", "uses", "valid", "rev"].includes(k))
          return field(
            k,
            titles[k],
            "number",
            numeric[k],
            { min: ["valid", "count", "uses"].includes(k) ? 1 : 0 },
          );
        const defaults = {
          target: selected?.uid || "",
          id: selectedKey?.id || "",
        };
        return field(k, titles[k], "text", defaults[k] ?? "", {
          required: !["comment", "badge"].includes(k),
        });
      });
    const parts = [];
    if (presetAction)
      parts.push(
        select(
          "preset",
          t("Пресет", "Preset"),
          Object.entries(licensePresets).map(([id, preset]) => [
            id,
            preset.label,
            id === "beta_tester",
          ]),
        ),
      );
    parts.push(...inputs);
    if (!readOnly)
      parts.push(
        select(
          "reason",
          t("Причина", "Reason"),
          ["support", "security", "correction", "policy"].map((v) => [v, v]),
        ),
      );
    const f = form(
      (d) => {
        delete d.preset;
        if (fields[action].split(" ").includes("features")) {
          d.features = Object.keys(featureLabels).filter(
            (id) => d["feature_" + id] === true,
          );
          for (const id of Object.keys(featureLabels)) delete d["feature_" + id];
        }
        return api("admin", {
          action,
          request_id: crypto.randomUUID(),
          ...d,
        });
      },
      labels[action],
      [...parts, ...authFields()],
      done,
    );
    box.replaceChildren(f);
    const presetPicker = f.querySelector('select[name="preset"]');
    if (presetPicker) {
      const apply = (value) => {
        const preset = licensePresets[value];
        if (!preset || value === "custom") return;
        for (const [key, entry] of Object.entries(preset)) {
          if (["label", "features", "badge"].includes(key)) continue;
          const input = f.elements.namedItem(key);
          if (input) input.value = entry;
        }
        const badge = f.elements.namedItem("badge");
        if (badge) badge.value = preset.badge || "";
        for (const id of Object.keys(featureLabels)) {
          const input = f.elements.namedItem("feature_" + id);
          if (input) input.checked = preset.features.includes(id);
        }
        const comment = f.elements.namedItem("comment");
        if (comment) comment.value = preset.label;
      };
      presetPicker.onchange = () => apply(presetPicker.value);
      apply(presetPicker.value);
    }
  }
  choice.onchange = () => {
    selected = null;
    selectedKey = null;
    rebuild();
  };
  rebuild();
  const id = sessionStorage.getItem("kk-command");
  if (id) {
    sessionStorage.removeItem("kk-command");
    api("admin/preview", { id })
      .then((r) => {
        choice.querySelector("select").disabled = true;
        box.replaceChildren(
          card(
            "Telegram · KK Admin",
            records(r.command),
            form(
              (d) => api("admin", { ...d, id_from_bot: id }),
              confirmText,
              authFields(),
              done,
            ),
          ),
        );
        output.replaceChildren();
      })
      .catch((e) => notify(errorText(e), true));
  }
}
function render() {
  if (["terms", "privacy"].includes(route)) {
    main.replaceChildren(
      card(
        t("Условия тестирования", "Test terms"),
        p(
          t(
            "Подключайте только собственные устройства и отправляйте только синтетические данные. Не передавайте пароли или ключи другим людям. Лицензия определяет доступные функции и лимит активных профилей.",
            "Connect only your own devices and send synthetic data only. Keep passwords and keys private. Your license determines available features and active profile limits.",
          ),
        ),
        el("h2", {}, t("Приватность", "Privacy")),
        p(
          t(
            "Для входа мы сохраняем имя, почту, хеш пароля и сведения о сеансах. Связь с Telegram и отправка отчётов включаются отдельно. Сохраняется только последний отчёт профиля. Отключение приёма удаляет его. Для удаления аккаунта откройте раздел безопасности.",
            "For authentication we store username, email, password hash and session details. Telegram linking and delivery are separate choices. We retain only the latest report per profile. Turning off uploads deletes it. To delete your account, visit Security.",
          ),
        ),
        link("/register", register),
        link("/", t("На главную", "Home")),
      ),
    );
    return;
  }
  const guest = !user || user.state === "bootstrap" || !!token;
  main.replaceChildren(guest ? auth() : cabinet());
  const active = main.querySelector("nav [aria-current]");
  if (active)
    active.parentElement.scrollLeft = Math.max(0, active.offsetLeft - 30);
  document.title =
    (guest ? "KK Account" : sections[route]?.[0] || "KK Account") + " · KARTA";
}
async function refresh() {
  try {
    user = await api("me");
  } catch (e) {
    if (e.status !== 401) throw e;
    user = null;
  }
  render();
}
async function boot() {
  try {
    await api("csrf");
    await refresh();
  } catch (e) {
    main.replaceChildren(
      card("KARTA", p(errorText(e)), button(t("Повторить", "Retry"), boot)),
    );
  }
}
boot();

window.addEventListener("pageshow", (event) => {
  if (event.persisted) location.reload();
});
