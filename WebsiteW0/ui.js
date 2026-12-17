const $ = (q) => document.querySelector(q),
  t = (s) => s.split("|")[+en] || s.split("|")[0],
  range = (n, f) => Array.from({ length: n }, (_, i) => f(i)).join(""),
  esc = (s) =>
    String(s)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll('"', "&quot;");
const pic = (id, size = 34) => {
  if (/^a[0-9]+$/.test(id))
    return assetPicture(cubKeys[+id.slice(1)], size, id);
  if (/^b\d+$/.test(id)) return beePicture(+id.slice(1), size);
  if (/^i\d+$/.test(id)) return itemPicture(+id.slice(1), size);
  return (
    '<img width="' +
    size +
    '" height="' +
    size +
    '" src="' +
    assets[id] +
    '" alt="" title="W0 sample">'
  );
};
const av = (id, size = 44) =>
  `<span class="avatar">${typeof id === "string" && assetByKey.has(id) ? assetPicture(id, size) : pic("a" + id, size)}</span>`;
const icon = (key) =>
  `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[key]}"/></svg>`;
const btn = (label, action, c = "", name = "") =>
  `<button type="button" class="${c}" onclick="${action}" ${name ? 'aria-label="' + name + '"' : ""}>${label}</button>`;
const link = (key, label = "", c = "") =>
  `<a href="#${key}" class="${c}">${label || t(titles[key])}</a>`;
const line = (a, b = "", c = "") => `<div class="line ${c}">${a}${b}</div>`;
const box = (s, c = "") => `<section class="${c}">${s}</section>`;
const tabs = (arr, val = "tab", v = tab) =>
  `<div class="tabs">${arr.map((x, i) => btn(t(x), val + "=" + i + ";render()", v === i ? "on" : "")).join("")}</div>`;
const tag = (s) => `<small>${t(s)}</small>`,
  head = (s, a = "") => line("<h1>" + t(s) + "</h1>", a, "spread heading"),
  sub = (s) => "<p>" + t(s) + "</p>";
const contour = () =>
  `<svg class="map" viewBox="0 0 900 440" preserveAspectRatio="xMidYMid slice" fill="none" stroke="currentColor">${range(44, (i) => `<path transform="translate(${i * 11 - 260} ${i * 8 - 180})" d="M-50 455C130 190 190 500 355 277S740 371 750 71S995 115 1080 -80"/>`)}</svg>`;
const menuKeys = [
  "dash",
  "rank",
  "advisor",
  "builder",
  "recipe",
  "bond",
  "settings",
  "home",
];
function navigation() {
  return menuKeys
    .map(
      (k, i) =>
        ([0, 1, 6].includes(i)
          ? tag(
              [
                "Workspace",
                "Инструменты|Game tools",
                "",
                "",
                "",
                "",
                "Профиль|Profile",
              ][i],
            )
          : "") +
        link(
          k,
          icon(k) + t(titles[k]),
          page === k ||
            (page === "overview" && k === "dash") ||
            (page === "player" && k === "rank")
            ? "active"
            : "",
        ),
    )
    .join("");
}
const brand = () => link("home", "KARTA", "brand"),
  controls = () =>
    line(
      btn(en ? "RU" : "EN", "en=!en;render()", "bare") +
        btn(icon("tune"), "preferences()", "bare", "Design") +
        btn(icon("menu"), "modal(navigation())", "bare mobile", "Menu"),
    );
function showTools(){
  if(!$(".tile")){
    window.addEventListener("hashchange",()=>$(".tile")?.parentElement.previousElementSibling.scrollIntoView(),{once:true});
    location.hash="home";
  } else $(".tile").parentElement.previousElementSibling.scrollIntoView();
}
function shell(body, workspace) {
  const toolsLink = btn(t("Инструменты|Tools"),"showTools()","bare");
  const helpLink = btn(t("Помощь|Help"),"help()","bare");
  let top = `<header>${brand()}<nav>${link("product")+toolsLink+helpLink+link("dash","Workspace "+icon("up"))}</nav>${controls()}${link("login",t("Войти|Sign in"),"primary")}</header>`;
  return workspace
    ? `<aside>${brand()}${navigation()}${link("settings", av(avatar, 36) + "<b>" + esc(display) + "</b>" + icon("next"), "foot")}</aside><article><header>${btn(icon("menu"), "modal(navigation())", "bare mobile", "Menu")}<div class="mobile">${brand()}</div><div class="desktop">Workspace　 /　 ${t(titles[page])}</div><span class="grow"></span>${tag("Демо|Demo")}${controls().replace(btn(icon("menu"), "modal(navigation())", "bare mobile", "Menu"), "")}</header><main>${body}</main></article>`
    : top + '<main class="public">' + body + "</main>";
}
const dlg = $("dialog");
function modal(s) {
  dlg.removeAttribute("style");
  dlg.innerHTML = btn(icon("close"), "dlg.close()", "bare close", "Close") + s;
  dlg.setAttribute("aria-label",dlg.querySelector("h2")?.textContent || dlg.querySelector(".studio-window")?.getAttribute("aria-label") || dlg.querySelector("img")?.alt || t("Меню|Menu"));
  if (!dlg.open) dlg.showModal();
}
let timer;
function notice(s) {
  $("output").textContent = t(s);
  clearTimeout(timer);
  timer = setTimeout(() => ($("output").textContent = ""), 2500);
}
function preferences() {
  modal("<h2>" + t("Внешний вид|Appearance") + "</h2>" + appearanceControls());
}
function help() {
  modal(
    "<h2>" +
      t("Помощь|Help") +
      "</h2>" +
      ["FAQ|FAQ", "Инструкция|Guide", "Changelog"]
        .map(
          (x, i) =>
            `<details><summary>${t(x)}</summary>${sub(["Для расчётов аккаунт не нужен. Продажи закрыты.|Calculators work without an account. Sales are closed.", "Выберите пчелу в Hive Builder, измените уровень и откройте расчёт прокачки.|Choose a bee in Hive Builder, change its level, then open Bond.", "W0 · Три варианта оформления и демоданные.|W0 · Three styles and sample data."][i])}</details>`,
        )
        .join("") +
      '<a href="https://t.me/KKarta_app" target="_blank" rel="noopener">Telegram ↗</a>',
  );
}
function storePage() {
  let detail = page === "product";
  return (
    box(
      contour() +
        `<div class="pitch">${tag("BEE SWARM SIMULATOR")}<h1>Konturnaya Karta</h1>${sub("Игровой клиент и личный кабинет для управления профилями и анализа сессий.|Game client and workspace for managing profiles and reviewing sessions.")}${line(detail ? link("login", t("Войти|Sign in"), "primary") : link("product", t("О продукте|View product") + icon("arrow"), "primary"), link("dash", t("Открыть демо|Open demo"), "secondary"))}${tag("Цена и срок доступа пока не утверждены|Pricing and duration to be confirmed")}</div><button type="button" class="client" aria-label="KartaUI" onclick="modal(this.innerHTML)"><svg class="studio-window" viewBox="220 45 804 540" role="img" aria-label="KartaUI"><image href="${assets.client}" width="1244" height="630"/></svg></button>`,
      "hero",
    ) +
    (detail
      ? box(
          "<h2>" +
            t("Доступ|Access") +
            "</h2>" +
            line(
              "<small>" +
                t("Вариант лицензии|License option") +
                " —</small><button disabled>" +
                t("Купить|Buy") +
                "</button>",
              btn(t("Активация|Activate"), "activation()"),
              "wrap",
            ) +
            sub(
              "Подключение по коду устройства через KK Account. Оплата отключена.|Pair with KK Account using a device code. Checkout disabled.",
            ),
        )
      : "") +
    head("Игровые инструменты|Game tools", tag("Без регистрации|No sign-in")) +
    '<div class="grid">' +
    ["advisor", "rank", "recipe"]
      .map((k, i) =>
        link(
          k,
          `<div class="art">${[
            ["b2", "b0", "b1"],
            ["a2", "a5", "a9"],
            ["i8", "i14", "i10"],
          ][i]
            .map((x) => pic(x, 52))
            .join(
              "",
            )}</div>${line("<h2>" + t(titles[k]) + "</h2>", icon("up"), "spread")}${sub(["Состав улья и рекомендации|Composition and recommendations", "История позиций игроков|Player rank history", "Материалы и время крафта|Materials and crafting time"][i])}`,
          "tile",
        ),
      )
      .join("") +
    "</div>" +
    line(
      btn("FAQ · Changelog", "help()", "bare"),
      link("builder") + link("bond"),
      "footer wrap",
    )
  );
}
function activation() {
  modal(
    "<h2>" +
      t("Ключ доступа|Access key") +
      '</h2><input readonly value="W0-DEMO">' +
      sub("Настоящие ключи не принимаются.|Real keys are not accepted.") +
      btn(
        t("Проверить|Check"),
        "notice('Демо · лицензия не изменена|Demo · license unchanged');dlg.close()",
      ),
  );
}
