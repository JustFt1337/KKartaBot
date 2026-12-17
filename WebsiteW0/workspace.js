const clock = (n) => new Date(n * 1000).toISOString().slice(11, 19);
function chart(
  i,
  large = false,
  color = accounts[i]?.[6] || "#bba0fa",
  end = accounts[i]?.[3] || 1,
  start = 0.1,
) {
  let id = "plot" + i,
    N = large ? 100 : 38,
    vals = Array.from({ length: N }, (_, j) =>
      Math.max(
        0,
        Math.min(
          1,
          j / (N - 1) +
            Math.sin(j * 0.55 + i) * 0.086 +
            Math.cos(j * 2.9 + i) * 0.04 +
            Math.sin(j * 0.21) * 0.065,
        ),
      ),
    );
  vals[0] = 0;
  vals[N - 1] = 1;
  let points = vals
    .map((v, j) => (j * 360) / (N - 1) + "," + (96 - v * 86))
    .join(" ");
  return `<div class="plot ${large ? "big" : ""}"><svg viewBox="0 0 360 100" preserveAspectRatio="none" width="100%" height="100%"><defs><linearGradient id="${id}" x2="0" y2="1"><stop stop-color="${color}" stop-opacity=".24"/><stop offset="1" stop-color="${color}" stop-opacity="0"/></linearGradient></defs><polygon points="0,100 ${points} 360,100" fill="url(#${id})"/><polyline points="${points}" fill="none" stroke="${color}" stroke-width="2" vector-effect="non-scaling-stroke"/></svg>${large ? `<input type="range" min="0" max="99" value="99" aria-label="Trace" oninput="this.parentNode.style.setProperty(&quot;--cursor&quot;,this.value*100/99+&quot;%&quot;);this.nextElementSibling.textContent=JSON.parse(this.dataset.series)[this.value]" data-series='${JSON.stringify(vals.map((v) => ((end - start) * v + start).toFixed(2) + " T"))}'><b>${end} T</b>` : ""}</div>`;
}
const identity = (i) =>
  line(
    av(accounts[i][1]),
    `<div><h3>${accounts[i][0]}</h3><span class="status ${i === 5 ? "off" : ""}">${i === 5 ? t("Офлайн|Offline") : accounts[i][2]}</span></div>`,
  );
function dashboard() {
  return (
    head(
      "Игровые аккаунты|Game accounts",
      btn(
        icon("plus") + t("Подключить|Connect"),
        "location.hash='device'",
        "primary",
      ),
    ) +
    line(
      select(
        [
          "Все аккаунты · 6|All accounts · 6",
          "Онлайн · 5|Online · 5",
          "Офлайн · 1|Offline · 1",
        ],
        filter,
        "filter=+this.value",
      ),
      line(
        btn(icon("dash"), "list=false;render()", list ? "bare" : "on", "Grid") +
          btn(
            icon("table"),
            "list=true;render()",
            list ? "on" : "bare",
            "Table",
          ),
      ),
      "spread toolbar",
    ) +
    `<div class="${list ? "rows" : "grid"}">${accounts.map(([n, a, field, h, r, u, color], i) => ((filter === 1 && !u) || (filter === 2 && u) ? "" : btn(line(identity(i), icon("next"), "spread") + line("<strong>" + h + " T</strong>", `<span class="rate">${r ? "↗ " + honey(r) + "/" + t("ч|h") : "—"}</span>`, "spread nums") + (list ? "" : u ? chart(i) : '<div class="plot empty">' + t("Нет активной сессии|No active session") + "</div>") + line(icon("time") + clock(u), u ? '<span class="grow"></span>' + [0, 1, 2].map((j) => pic("i" + ((i + j) % 3), 24)).join("") : "", "meta"), `idx=${i};location.hash='overview'`, "account"))).join("")}</div>` +
    sub(
      "Демонстрационные данные · Т = триллион мёда|Sample data · T = trillion honey",
    )
  );
}
function overview() {
  let [n, a, f, h, r, u, c] = accounts[idx],
    net = (r * u) / 3600;
  let panels = [
    () =>
      `<div class="metrics">${["Мёд|Honey", "В час|Per hour", "За сессию|Session net", "Время игры|Uptime"].map((x, i) => "<div>" + tag(x) + "<strong>" + [honey(h), r ? r + " T" : "—", u ? "+" + net.toFixed(2) + " T" : "—", clock(u)][i] + "</strong></div>").join("")}</div>` +
      (u
        ? box(
            line(
              "<h2>" + t("Баланс мёда|Honey balance") + "</h2>",
              tabs(["Сессия|Session", "15 мин|15 min"], "interval", interval),
              "spread",
            ) +
              chart(
                idx + interval,
                true,
                c,
                h,
                h - (r * (interval ? 900 : u)) / 3600,
              ) +
              line(tag(clock(interval ? u - 900 : 0)), tag(clock(u)), "spread"),
          )
        : sub("Офлайн|Offline")) +
      '<div class="split">' +
      box(
        "<h2>" +
          t("Нектары|Nectars") +
          "</h2>" +
          [
            "Comforting",
            "Motivating",
            "Satisfying",
            "Refreshing",
            "Invigorating",
          ]
            .map((x, i) =>
              line(
                assetPicture("nectar:"+x,22)+x,
                `<meter min="0" max="100" value="${[97, 97, 54, 9, 85][i]}"></meter>${["23:10", "23:23", "13:00", "02:05", "20:19"][i]}`,
                "nectar",
              ),
            )
            .join(""),
      ) +
      box(
        "<h2>" +
          t("Активные плантеры|Active planters") +
          "</h2>" +
          [0, 1, 2]
            .map((i) =>
              line(
                pic("i" + i),
                stockNames[i] +
                  '<span class="grow"></span>' +
                  ["01:18:57", "00:58:33", "01:13:12"][i],
                "row",
              ),
            )
            .join(""),
      ) +
      "</div>",
    () =>
      box(
        "<h2>" +
          t("Изменения инвентаря|Inventory changes") +
          "</h2>" +
          stockNames
            .slice(3)
            .map((x, i) =>
              line(
                pic("i" + (i + 3)),
                x +
                  '<span class="grow"></span>' +
                  demoStock[i + 3].toLocaleString() +
                  "　" +
                  [
                    "−3",
                    "+1",
                    "−25",
                    "−3",
                    "+51",
                    "+23",
                    "+109",
                    "+7",
                    "+65",
                    "−3",
                    "+25",
                    "−3",
                    "+31",
                  ][i],
                "row",
              ),
            )
            .join(""),
      ),
    () =>
      box(
        "<h2>" +
          t("Амулеты|Amulets") +
          "</h2>" +
          line(
            range(7, (i) => pic("m" + i, 42)),
            "",
            "wrap",
          ) +
          sub("Blender · Enzymes　8 / 1 000") +
          sub("Quests · Polar Bear 1 867　Black Bear 721") +
          sub("Dapper Bear · Thimble 1.5 ★") +
          sub("Guiding Star · Clover 33%　Mushroom 27%") +
          link("builder", "Hive Builder →"),
      ),
    () =>
      box(
        "<h2>" +
          t("Журнал сессий|Session log") +
          "</h2>" +
          sub("17.12 · " + clock(u) + " · " + f) +
          sub("16.12 · 01:22:05 · Clover Field") +
          sub("Buff uptime · —") +
          sub("Disconnect Diagnostics · " + t("Нет событий|No events")),
      ),
  ];
  return (
    link("dash", "← " + t(titles.dash)) +
    head(
      n,
      select(
        accounts.map((x) => x[0]),
        idx,
        "idx=+this.value",
      ),
    ) +
    tabs([
      "Обзор|Overview",
      "Инвентарь|Inventory",
      "Прогресс|Progress",
      "Сессии|Sessions",
    ]) +
    panels[tab]()
  );
}
function rankings() {
  let score = (i) =>
      (105.46 - i * 4.28 - historyDate * 1.25) * (period ? 67 : 1),
    star = (i) =>
      btn(
        icon("star"),
        `favorites.has(${i})?favorites.delete(${i}):favorites.add(${i});render()`,
        favorites.has(i) ? "fav" : "bare",
        "Favorite " + players[i],
      );
  if (page === "player")
    return (
      link("rank", "← " + t(titles.rank)) +
      head(players[person], star(person)) +
      box(
        line(av(person, 64), sub("Roblox · " + t("Демоаватар|Sample avatar"))) +
          sub(
            "Daily Honey · " +
              (105.46 - person * 4.28 - historyDate * 1.25).toFixed(2) +
              " T　 #" +
              (person + 1),
          ) +
          sub(
            "All-Time · " +
              ((105.46 - person * 4.28) * 67).toFixed(2) +
              " T　 Personal best · —",
          ) +
          "<h2>" +
          t("Мёд за день|Daily honey") +
          "</h2>" +
          chart(person, true, "#c7adff", +(105.46 - person * 4.28).toFixed(2)) +
          sub(
            t("Позиции за 3 дня|Rank over 3 days") +
              "　#" +
              (person + 3) +
              " → #" +
              (person + 2) +
              " → #" +
              (person + 1),
          ) +
          btn(
            t("Подписка|Follow"),
            "notice('Доставка Telegram отключена|Telegram delivery disabled')",
          ),
      )
    );
  return (
    head("Рейтинги|Leaderboards") +
    line(
      tabs(["Top 100", "Избранное|Favorites"]),
      select(
        ["17.12 · 18:00 UTC", "16.12 · 18:00 UTC"],
        historyDate,
        "historyDate=+this.value",
      ),
      "spread wrap",
    ) +
    box(
      line(
        "<h2>Top Honeymakers</h2>",
        select(["Daily", "All-Time"], period, "period=+this.value"),
        "spread",
      ) +
        `<input type="search" placeholder="${t("Поиск игрока|Search player")}" oninput="document.querySelectorAll('.player').forEach(x=>x.hidden=!x.textContent.toLowerCase().includes(this.value.toLowerCase()))">` +
        players
          .map((x, i) =>
            tab && !favorites.has(i)
              ? ""
              : line(
                  btn(
                    "#" +
                      (i + 1) +
                      av(i, 36) +
                      x +
                      '<span class="grow"></span>' +
                      score(i).toFixed(2) +
                      " T",
                    `person=${i};location.hash='player'`,
                    "bare grow",
                  ),
                  star(i),
                  "row player",
                ),
          )
          .join("") +
        sub(
          tab && !favorites.size
            ? "Выберите звезду рядом с игроком|Star a player to add them"
            : "Демо · выборка из 10 игроков|Demo · sample of 10 players",
        ),
    )
  );
}
function picker() {
  const portraits=assetEntries.filter(e=>e.category==="Bee Portraits"),ready=portraits.filter(e=>approvedAsset(e.key));
  modal(
    "<h2>" +
      t("Выберите аватар|Choose avatar") +
      '</h2><div class="picker">' +
      range(10, (i) =>
        btn(
          av(i, 54),
          `avatar=${i};dlg.close();render()`,
          i === avatar ? "on" : "",
          "Cub " + i,
        ),
      ) +
      "</div><h3>"+t("Игровые портреты|Game portraits")+"</h3>"+sub(ready.length+" / "+portraits.length+" · "+t("подтверждено|verified"))+'<div class="picker">'+ready.map(e=>'<button data-portrait="'+esc(e.key)+'" title="'+esc(e.name)+'">'+assetPicture(e.key,54)+'</button>').join("")+"</div>"+(ready.length===0?sub("Портреты появятся после проверки текстур.|Portraits unlock after texture review."):"")+link("assets")+btn(t("Сбросить|Reset"), "avatar=5;dlg.close();render()"),
  );
  dlg.querySelectorAll("[data-portrait]").forEach(b=>b.onclick=()=>{avatar=b.dataset.portrait;dlg.close();render()});
}
function settings() {
  return (
    head("KK Account") +
    tabs([
      "Профиль|Profile",
      "Вид|Appearance",
      "Защита|Security",
      "Доступ|Access",
      "Приватность|Privacy",
    ]) +
    box(
      [
        line(
          av(avatar, 72),
          "<div><h2>" +
            esc(display) +
            "</h2>" +
            tag("Founder　·　Beta Tester") +
            "</div>",
        ) +
          btn(
            t("Выбрать аватар|Choose avatar"),
            "picker()",
            "secondary pickerbtn",
          ) +
          `<form id="profile"><label>${t("Имя|Display name")}<input maxlength="32" required value="${esc(display)}" name="display"></label><label>Username<input readonly value="justft_demo"></label><label>Bio<input name="bio" maxlength="120" value="${esc(bio)}"></label><button class="primary">${t("Сохранить|Save")}</button></form>` +
          btn(
            "KK ID　W0-001　⧉",
            `navigator.clipboard.writeText('W0-001').then(()=>notice('Скопировано|Copied')).catch(()=>notice('W0-001'))`,
            "bare",
          ),
        appearanceControls() +
          sub("Язык|Language") +
          select(["Русский", "English"], +en, "en=!!+this.value") +
          sub("Часовой пояс|Time zone") +
          '<input list="zones" value="' +
          esc(zone) +
          '" onchange="zone=this.value"><datalist id="zones">' +
          Intl.supportedValuesOf("timeZone")
            .map((x) => "<option>" + x + "</option>")
            .join("") +
          "</datalist>" +
          sub("Формат|Format") +
          select(["1.25 T", "1 250 000 000 000"], fmt, "fmt=+this.value") +
          '<label><input type="checkbox" ' +
          (motion ? "checked" : "") +
          " onchange=\"motion=this.checked;saveAppearance();document.body.classList.toggle('still',this.checked)\"> Reduced motion</label>",
        link("recover", t("Сменить пароль|Change password")) +
          sub("Email · demo@example.invalid") +
          sub("Chromium · " + t("Текущая сессия|Current session")) +
          link(
            "device",
            t("Подключить устройство|Connect device"),
            "secondary",
          ) +
          btn(t("Выйти везде|Log out everywhere"), "location.hash='login'") +
          sub("2FA · " + t("В проекте|Planned")),
        sub("Лицензия · нет данных|License · no data") +
          btn(t("Активировать ключ|Activate key"), "activation()") +
          sub("Telegram · " + t("Не подключён|Not connected")) +
          link("profiles"),
        sub("Настройки видимости · макет|Visibility settings · preview") +
          [
            "Профиль|Profile",
            "Улей|Hive",
            "Статистика|Stats",
            "Коллекции|Collections",
          ]
            .map((x, i) =>
              line(
                t(x),
                select(
                  ["Только я|Only me", "Все|Public"],
                  privacy[i],
                  "privacy[" + i + "]=+this.value",
                ),
                "spread row",
              ),
            )
            .join(""),
      ][tab],
      "formbox",
    )
  );
}

function honey(x) {
  return fmt ? (x * 1e12).toLocaleString(en ? "en-US" : "ru-RU") : x + " T";
}
