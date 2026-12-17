for (let key of ["400Regular", "700Bold"]) {
  let face = new FontFace("Inter", "url(" + assets[key] + ")", {
    weight: key.slice(0, 3),
  });
  document.fonts.add(face);
  face.load();
}
let page;
function auth() {
  let login = page === "login",
    reg = page === "register";
  let next = {
    login: "profiles",
    register: "verify",
    recover: "reset",
    reset: "login",
    verify: "profiles",
    device: "confirm",
    confirm: "profiles",
    profiles: "dash",
    cancel: "device",
    expired: "device",
  }[page];
  let input = (label, type, value, extra = "") =>
    `<label>${label}<input required autocomplete="off" type="${type}" value="${value}" ${extra}></label>`;
  return box(
    contour() +
      `<div class="authbrand">${brand()}Konturnaya Karta</div><div class="authform"><h1>${t(titles[page])}</h1>${sub("Демо · используйте только тестовые данные|Demo · use sample data only")}<form autocomplete="off" data-next="${next}">
${reg ? input("Username", "text", "demo_user") : ""}
${login || reg || page === "recover" ? input("Email", "email", "demo@example.invalid") : ""}
${login || reg || page === "reset" ? input(t("Пароль|Password"), "password", "demo-only", 'minlength="8"') : ""}
${page === "device" || page === "verify" ? input(t("Демокод|Demo code"), "text", "123456", 'pattern="123456"') : ""}
${page === "confirm" ? sub("Разрешить доступ KartaUI? · 123456|Allow access for KartaUI? · 123456") + line(link("cancel", t("Отмена|Cancel")),link("expired", t("Код истёк|Code expired")), "spread") : ""}
${page === "profiles" ? select([...accounts.map((x) => x[0]), t("Создать|Create")], idx, "idx=+this.value", "Profile") + (idx === 6 ? input(t("Имя|Name"), "text", "Demo") : "") : ""}
<button class="primary">${t(login ? "Войти|Sign in" : reg ? "Создать аккаунт|Create account" : "Продолжить|Continue")}${icon("arrow")}</button></form>
${login ? btn("Telegram", "location.hash='confirm'", "secondary") + line(link("recover", t("Забыли пароль?|Forgot password?")), link("register"), "spread") + link("device") : link("login")}</div>`,
    "auth",
  );
}
function render() {
  hideHint();
  const draft=$("#profile");
  const inputs=draft && page==="settings" && tab===0 ? new FormData(draft) : null;
  choices.length = 0;
  saveAppearance();
  document.body.classList.toggle("still", motion);
  document.documentElement.lang = en ? "en" : "ru";
  document.body.dataset.skin = skin;
  document.body.dataset.theme =
    theme === "system"
      ? matchMedia("(prefers-color-scheme:light)").matches
        ? "light"
        : "dark"
      : theme;
  const pages = {
    dash: dashboard,
    overview,
    settings,
    rank: rankings,
    player: rankings,
    builder: hivePage,
    advisor: hivePage,
    recipe: recipePage,
    bond: bondPage,
    ...(devAssets ? {assets: assetExplorer} : {}),
  };
  $("#app").innerHTML = shell(
    (pages[page] || (["home", "product"].includes(page) ? storePage : auth))(),
    !!pages[page],
  );
  if(inputs && $("#profile")) for(const [key,value] of inputs) $("#profile").elements[key].value=value;
  bindAssetExplorer();
  document.title = "KARTA · " + t(titles[page]);
  for (const el of document.querySelectorAll(".tabs .on"))
    el.parentNode.scrollLeft = Math.max(0,el.getBoundingClientRect().right-el.parentNode.getBoundingClientRect().right+4);
}
const devAssets = location.protocol === "file:" && location.search === "?dev";
function route() {
  dlg.close();
  tab = 0;
  page = location.hash.slice(1);
  if ((!devAssets && page==="assets") || !Object.hasOwn(titles, page)) page = "home";
  if (idx === 6 && page !== "profiles") idx = 0;
  render();
  scrollTo(0, 0);
}
document.addEventListener("submit", (e) => {
  e.preventDefault();
  let f = e.target;
  if (f.id === "profile") {
    let d = new FormData(f);
    display = d.get("display").trim() || "JustFt";
    bio = d.get("bio");
    render();
    notice("Сохранено в демо|Saved in demo");
  } else {
    f.querySelector("button.primary").disabled = true;
    f.querySelector("button.primary").textContent = "…";
    setTimeout(() => {
      if (f.isConnected) location.hash = f.dataset.next;
    }, 350);
  }
});
dlg.onclick = (e) => {
  if (e.target.closest("a")) dlg.close();
};
window.onhashchange = route;
matchMedia("(prefers-color-scheme:light)").onchange = () => {
  if (theme === "system") render();
};
route();
