const appearanceKey = "karta.w0.appearance.v1";
const skinNames = ["Graphite", "Soft Glass", "Native"];
const modeNames = ["dark", "light", "system"];
function loadAppearance() {
  try {
    const saved = JSON.parse(localStorage.getItem(appearanceKey) || "null");
    if (saved && skinNames.includes(saved.skin)) skin = saved.skin;
    if (saved && modeNames.includes(saved.theme)) theme = saved.theme;
    if (saved && typeof saved.en === "boolean") en = saved.en;
    if (saved && typeof saved.motion === "boolean") motion = saved.motion;
  } catch (_) {}
}
function saveAppearance() {
  try {
    localStorage.setItem(
      appearanceKey,
      JSON.stringify({ skin, theme, en, motion }),
    );
  } catch (_) {}
}
function appearanceControls() {
  return (
    "<h3>" +
    t("Стиль интерфейса|Interface style") +
    '</h3><div class="theme-grid">' +
    skinNames
      .map(
        (x, i) =>
          '<button class="theme-choice ' +
          (skin === x ? "selected" : "") +
          '" aria-pressed="' +
          (skin === x) +
          '" onclick="chooseStyle(' +
          i +
          ')"><span class="theme-thumb thumb-' +
          i +
          '"><i></i><span><b></b><em></em><em></em></span></span><b>' +
          (x === "Native" ? "Karta Native" : x) +
          "</b></button>",
      )
      .join("") +
    "</div><h3>" +
    t("Цветовой режим|Color mode") +
    '</h3><div class="line wrap">' +
    modeNames
      .map(
        (x, i) =>
          '<button aria-pressed="' +
          (theme === x) +
          '" class="' +
          (theme === x ? "primary" : "") +
          '" onclick="chooseMode(' +
          i +
          ')">' +
          t(["Тёмная|Dark", "Светлая|Light", "Системная|System"][i]) +
          "</button>",
      )
      .join("") +
    "</div>" +
    sub(
      "Стиль и цветовой режим сохраняются отдельно в этом браузере.|Style and color mode are stored independently in this browser.",
    )
  );
}
function refreshAppearance() {
  const open = dlg.open;
  render();
  if (open) preferences();
}
function chooseStyle(i) {
  if (skinNames[i]) {
    skin = skinNames[i];
    refreshAppearance();
  }
}
function chooseMode(i) {
  if (modeNames[i]) {
    theme = modeNames[i];
    refreshAppearance();
  }
}
loadAppearance();
