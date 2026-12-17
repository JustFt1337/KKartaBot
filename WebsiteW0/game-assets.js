const assetEntries = kartaAssetRegistry.entries;
const assetByKey = new Map(assetEntries.map((e) => [e.key, e]));
const previewMedia = globalThis.kartaPreview || {};
const inReview = Object.keys(privateReview).length > 0;
function approvedAsset(key) {
  const e = assetByKey.get(key),
    a = kartaAssetPack[key];
  return e &&
    e.visualStatus !== "conflict" &&
    a?.rights === "approved" &&
    a.visualStatus === "verified" &&
    a.sourceSha256 === e.sha256 &&
    /^game-assets\/[a-z0-9-]+-[a-f0-9]{12}\.webp$/.test(a.path)
    ? a
    : null;
}
function localAsset(key) {
  const e = assetByKey.get(key),
    a = privateReview[key];
  const file=previewMedia[key];
  if (typeof file==="string" && /^private\/[a-zA-Z0-9-]+\.(webp|png)$/.test(file))
    return {path:file,rights:"review-only"};
  return (
    approvedAsset(key) ||
    (e &&
    a?.rights === "review-only" &&
    a.sourceSha256 === e.sha256 &&
    /^review\/[a-f0-9]{64}\.webp$/.test(a.path)
      ? a
      : null)
  );
}
const portraitKeys = assetEntries
  .filter((e) => e.category === "Bee Portraits")
  .map((e) => e.key);
const cubKeys = [
  "Robo",
  "Stick",
  "Brown",
  "Doodle",
  "Gingerbread",
  "Noob",
  "Gloomy",
  "Peppermint",
  "Snow",
  "Bee",
  "Star",
  "Petal",
].map((x) => "cub:" + x + " Cub");
const avatarGroups = ["Bee Portraits", "NPC & Bears", "Cub Buddy Skins"];
const validAvatar = (key) =>
  avatarGroups.includes(assetByKey.get(key)?.category) &&
  (key.startsWith("npc:") ? !!localAsset("model:"+key) : !!localAsset(key) || (cubKeys.includes(key) && !!assets["a"+cubKeys.indexOf(key)]));
const amuletKeys = [
  "King Beetle",
  "Moon",
  "Supreme Ant",
  "Supreme Shell",
  "Diamond Stick Bug",
  "Supreme Cog",
  "Supreme Star",
].map((x) => "amulet:" + x + " Amulet");
function assetPicture(
  key,
  size = 34,
  legacy = null,
  face = false,
  inspection = false,
) {
  const e = assetByKey.get(key),
    a = key.startsWith("npc:") && !inspection ? localAsset("model:"+key) : localAsset(key),
    name = esc(e?.name || key);
  if (a && (inspection || e.visualStatus !== "conflict")) {
    let img = `<img src="${a.path}" class="game-raster" height="${size}" width="${size}" alt="${name}" loading="${inspection ? "lazy" : "eager"}" decoding="async" onerror="this.hidden=true;this.parentElement.classList.add('failed')">`;
    if (face && e.beeVisual) {
      const { body, face: tint } = e.beeVisual;
      if ([body, tint].every((v) => /^#[a-f0-9]{6}$/i.test(v)))
        return `<span class="game-face" style="--bee-body:${body};--bee-face:${tint};width:${size}px;height:${size}px"><span style="filter:url(#t${e.assetId})">${img}</span></span>`;
    }
    return img;
  }
  if(cubKeys.includes(key)) legacy="a"+cubKeys.indexOf(key);
  if (legacy && assets[legacy])
    return `<img class="legacy-game" title="W0 · demo" src="${assets[legacy]}" width="${size}" height="${size}" alt="${name}">`;
  return `<span class="asset-missing" style="--asset-size:${size}px" title="${name}">${name
    .split(" ")
    .slice(0, 2)
    .map((s) => s[0])
    .join("")}</span>`;
}
const beePicture = (i, size = 34, face = false) =>
  assetPicture(
    (face ? "bee:" : "bee3d:") + bees[i] + " Bee",
    size,
    i < 9 ? "b" + i : null,
    face,
  );
const itemAssetKeys = stockNames.map((x, i) =>
  i < 3 ? "planter:" + x + " Planter" : "item:" + x,
);
const itemPicture = (i, size = 34) =>
  assetPicture(itemAssetKeys[i], size, "i" + i);
let assetQuery = "",
  assetCategory = "",
  assetStatus = "all",
  assetLimit = 60;
const statusText = (e) =>
  t(
    approvedAsset(e.key)
      ? "Допущено|Approved"
      : e.visualStatus === "conflict"
        ? "Конфликт|Conflict"
        : !localAsset(e.key)
          ? "Нет файла|Missing"
          : e.visualStatus === "verified"
            ? "Сверено|Matched"
            : "На проверке|In review",
  );
const isProblem = (e) =>
  e.visualStatus === "conflict" ||
  e.issue ||
  e.lowResolution ||
  !localAsset(e.key);
function assetMatches(e) {
  const q = assetQuery.trim().toLowerCase();
  return (
    (!assetCategory || e.category === assetCategory) &&
    {
      all: true,
      ready: !!approvedAsset(e.key),
      shared: !!e.sharedIdWith?.length,
      missing: !localAsset(e.key),
      problem: isProblem(e),
      review: e.visualStatus === "screened",
      matched: e.visualStatus === "verified",
      local: !!localAsset(e.key),
    }[assetStatus] &&
    (!q ||
      [e.key, e.name, e.assetId, e.recognitionId, ...e.aliases]
        .join(" ")
        .toLowerCase()
        .includes(q))
  );
}
function assetDetails(key) {
  const e = assetByKey.get(key),
    a = localAsset(key);
  if (!e) return;
  const tile = () => assetPicture(key, 124, null, false, true);
  modal(
    "<h2>" +
      esc(e.name) +
      '</h2><div class="asset-preview"><div class="asset-light">' +
      tile() +
      '</div><div class="asset-dark">' +
      (e.beeVisual ? assetPicture(key, 124, null, true) : tile()) +
      "</div></div>" +
      (e.issue ? sub(esc(e.issue)) : "") +
      '<div class="facts">' +
      [
        ["ID", e.assetId],
        ["Recognition", e.recognitionId],
        ["Category", e.category],
        ["Review", e.visualStatus],
        ["Rights", approvedAsset(key)?.rights || e.rights],
        ["Original", e.width + " × " + e.height],
        ["Local", a && a.width + " × " + a.height],
        ["Alpha", String(e.alpha)],
        ["Source", e.source],
        ["Aliases", e.aliases.join(", ")],
        ["Shared ID", e.sharedIdWith?.join(", ")],
        ["Evidence", approvedAsset(key)?.evidence],
        ["SHA-256", e.sha256],
      ]
        .filter((x) => x[1])
        .map(([k, v]) =>
          line(
            "<small>" + k + "</small>",
            "<span>" + esc(v) + "</span>",
            "row",
          ),
        )
        .join("") +
      "</div>",
  );
}
function updateAssetResults() {
  const found = assetEntries.filter(assetMatches);
  $("#asset-count").textContent =
    found.length +
    " / " +
    assetEntries.length +
    " · " +
    t("Локально |Local ") +
    found.filter((e) => localAsset(e.key)).length +
    " · " +
    t("Допущено |Approved ") +
    found.filter((e) => approvedAsset(e.key)).length;
  $("#asset-results").innerHTML = found.length
    ? found
        .slice(0, assetLimit)
        .map(
          (e) =>
            `<button class="asset-tile" data-asset-key="${esc(e.key)}">${assetPicture(e.key, 52, null, !!e.beeVisual, true)}<span><b>${esc(e.name)}</b><small>${esc(e.category)}</small><small class="${isProblem(e) ? "loss" : ""}">${statusText(e)}</small></span></button>`,
        )
        .join("") +
      (found.length > assetLimit
        ? btn(
            t("Ещё|More") + " +" + Math.min(60, found.length - assetLimit),
            "assetLimit+=60;updateAssetResults()",
          )
        : "")
    : sub("Ничего не найдено|No results");
}
function assetExplorer() {
  const opts = kartaAssetRegistry.categories
    .map(
      (c) =>
        `<option ${c === assetCategory ? "selected" : ""} value="${esc(c)}">${esc(c)} (${assetEntries.filter((e) => e.category === c).length})</option>`,
    )
    .join("");
  return (
    head("Asset Explorer", tag("W0.1")) +
    sub(
      inReview
        ? "Закрытый просмотр. Сверка изображения не даёт прав на публикацию.|Private review. A visual match does not grant publishing rights."
        : "Сборка без закрытого кеша.|Build without private cache.",
    ) +
    box(
      `<div class="asset-filters"><label>${t("Поиск|Search")}<input id="asset-search" type="search" value="${esc(assetQuery)}" placeholder="${t("Название или ID|Name or ID")}"></label><label>${t("Категория|Category")}<select id="asset-category"><option value="">${t("Все|All")}</option>${opts}</select></label><label>${t("Статус|Status")}<select id="asset-status">${Object.entries(
        {
          all: "Все|All",
          local: "Локально|Local",
          matched: "Сверено|Matched",
          review: "На проверке|In review",
          problem: "Проблемные|Problems",
          missing: "Нет файла|Missing",
          shared: "Общий ID|Shared ID",
          ready: "Допущено|Approved",
        },
      )
        .map(
          ([v, n]) =>
            `<option value="${v}" ${assetStatus === v ? "selected" : ""}>${t(n)}</option>`,
        )
        .join(
          "",
        )}</select></label></div><p id="asset-count" aria-live="polite"></p><div id="asset-results" class="asset-grid"></div>`,
    )
  );
}
function bindAssetExplorer() {
  if (!$("#asset-results")) return;
  function reset() {
    assetLimit = 60;
    updateAssetResults();
  }
  $("#asset-search").oninput = (e) => {
    assetQuery = e.target.value;
    reset();
  };
  $("#asset-category").onchange = (e) => {
    assetCategory = e.target.value;
    reset();
  };
  $("#asset-status").onchange = (e) => {
    assetStatus = e.target.value;
    reset();
  };
  $("#asset-results").onclick = (e) => {
    const b = e.target.closest("[data-asset-key]");
    if (b) assetDetails(b.dataset.assetKey);
  };
  reset();
}
let pickedAvatar,
  groupIndex = 0,
  avatarQuery = "";
try {
  let key = localStorage.getItem("karta.w01.avatar");
  if (validAvatar(key) || /^\d$/.test(key || ""))
    avatar = validAvatar(key) ? key : +key;
} catch {}
function picker() {
  pickedAvatar = avatar;
  avatarQuery = "";
  groupIndex = Math.max(
    0,
    avatarGroups.indexOf(assetByKey.get(cubKeys[avatar] || avatar)?.category),
  );
  modal(
    "<h2>" +
      t("Выберите аватар|Choose avatar") +
      '</h2><div id="preview-avatar"></div><div id="avatar-tabs"></div><input id="avatar-search" type="search" placeholder="' +
      t("Найти персонажа|Find a character") +
      '"><div id="candidates" class="picker"></div>' +
      line(
        btn(t("Сбросить|Reset"), "pickedAvatar=5;showAvatar()"),
        btn(t("Сохранить|Save"), "commitAvatar()", "primary"),
        "spread",
      ),
  );
  $("#avatar-search").oninput = (e) => {
    avatarQuery = e.target.value;
    showAvatar();
  };
  showAvatar();
}
function showAvatar() {
  $("#preview-avatar").innerHTML = line(
    av(pickedAvatar, 78),
    "<b>" +
      esc(
        assetByKey.get(pickedAvatar)?.name ||
          assetByKey.get(cubKeys[pickedAvatar])?.name ||
          "Cub Buddy",
      ) +
      "</b>",
  );
  $("#avatar-tabs").innerHTML =
    `<div class="tabs">${["Пчёлы|Bees", "Медведи|Bears", "Cub Buddies"].map((x, i) => btn(t(x), `groupIndex=${i};avatarQuery='';document.getElementById('avatar-search').value='';showAvatar()`, groupIndex === i ? "on" : "")).join("")}</div>`;
  const q = avatarQuery.trim().toLowerCase();
  const choices = assetEntries.filter(
    (e) =>
      validAvatar(e.key) &&
      (q
        ? [e.name, ...e.aliases].join(" ").toLowerCase().includes(q)
        : e.category === avatarGroups[groupIndex]),
  );
  const grid = $("#candidates");
  grid.innerHTML =
    choices
      .map(
        (e) =>
          `<button class="${(cubKeys[pickedAvatar] || pickedAvatar) === e.key ? "on" : ""}" data-pick="${esc(e.key)}">${assetPicture(e.key, 54)}<span>${esc(e.name.replace(/ Bee$/, ""))}</span></button>`,
      )
      .join("") ||
    sub("Нет доступных портретов|No matching portraits");
  grid.querySelectorAll("[data-pick]").forEach(
    (x) =>
      (x.onclick = () => {
        pickedAvatar = x.dataset.pick;
        showAvatar();
        grid.querySelector(".on")?.focus({preventScroll:true});
      }),
  );
}
function commitAvatar() {
  avatar = pickedAvatar;
  dlg.close();
  render();
  try {
    localStorage.setItem("karta.w01.avatar", String(avatar));
    notice("Аватар сохранён|Avatar saved");
  } catch {
    notice("Только в текущей вкладке|This tab only");
  }
}

function mountTints() {
  function tint(id,hex) {
    const [r,g,b] = hex.slice(1).match(/../g).map(x=>parseInt(x,16)/255);
    return `<filter id="${id}" color-interpolation-filters="sRGB"><feColorMatrix type="matrix" values="${r} 0 0 0 0 0 ${g} 0 0 0 0 0 ${b} 0 0 0 0 0 1 0"/></filter>`;
  }
  const defs=assetEntries.filter(e=>e.beeVisual && /^\d+$/.test(e.assetId))
    .map(e=>tint("t"+e.assetId,e.beeVisual.face)).join("")+
    tint("teamRed","#ea4b47")+tint("teamBlue","#5b9fed")+tint("teamWhite","#1b2a35");
  document.body.insertAdjacentHTML(
    "beforeend",
    `<svg width="0" height="0" aria-hidden="true" style="position:absolute"><defs>${defs}</defs></svg>`,
  );
}
mountTints();
