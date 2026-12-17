function hivePage() {
  const builder = page === "builder",
    bee = hive[beeSlot],
    count = (i) => hive.filter((x) => x.type === i).length;
  const comb = `<div class="comb">${hive.map((b, i) => btn(beePicture(b.type, 42, true) + "<em>" + b.level + "</em>", `beeSlot=${i};render()`, (b.gift ? "gift " : "") + (i === beeSlot ? "chosen" : ""), bees[b.type] + " " + (i + 1))).join("")}</div>`;
  const mix = bees
    .map((x, i) =>
      count(i)
        ? line(
            pic("b" + i, 25) + x + " Bee",
            '<span class="grow"></span>× ' + count(i),
            "row",
          )
        : null,
    )
    .join("");
  let edit =
    "<h2>" +
    bees[bee.type] +
    " Bee　#" +
    (beeSlot + 1) +
    "</h2>" +
    select(bees, bee.type, "hive[beeSlot].type=+this.value", "Bee") +
    sub("Уровень|Level") +
    select(
      bond.map((_, i) => String(i + 1)),
      bee.level - 1,
      "hive[beeSlot].level=+this.value+1",
      "Level",
    ) +
    `<label><input type="checkbox" ${bee.gift ? "checked" : ""} onchange="hive[beeSlot].gift=this.checked;render()"> Gifted</label>` +
    sub("Мутация|Mutation") +
    select(
      ["—", "Attack", "Energy", "Gather Amount"],
      +bee.mutation,
      "hive[beeSlot].mutation=+this.value",
    ) +
    sub("Beequip") +
    select(
      ["—", "Toy Horn", "Toy Drum", "Paperclip"],
      +bee.equip,
      "hive[beeSlot].equip=+this.value",
    ) +
    sub(
      "Совместимость экипировки не проверяется.|Equipment compatibility is unchecked.",
    ) +
    link("advisor", "Hive Advisor →", "primary");
  let advice =
    "<h2>Blue Hive · Focus</h2>" +
    sub("Источники по составу|Composition sources") +
    "<strong>" +
    count(6) +
    " Music Bee</strong>" +
    sub(
      "Правило BSS Optimizer учитывает каждую Music и по одной Looker и Commander. Дополнительные источники от Beequips не учтены.|BSS Optimizer counts every Music and one each of Looker and Commander. Extra beequip sources are excluded.",
    ) +
    sub(
      count(6) < 3
        ? "После Pop Star приоритет высокий. Проверьте возможность добавить Music до трёх источников.|After Pop Star prioritize reaching three sources with Music."
        : "Порог 3 достигнут. Реальный uptime нужен для оценки покрытия.|Threshold of 3 reached. Coverage needs observed uptime.",
    ) +
    line(
      "<b>Gifted</b>",
      hive.filter((x) => x.gift).length + " / " + hive.length,
      "spread row",
    ) +
    sub(
      "SSA и экипировка не указаны. Для выбора стадии укажите Pop Star в полной версии.|SSA and gear unknown. Stage requires Pop Star information in the full version.",
    ) +
    link("builder", t("Изменить улей|Edit hive"), "primary");
  return (
    head(
      titles[page],
      btn(
        t("Загрузить демо|Load demo"),
        "hive=sample();render();notice('Пример загружен|Sample loaded')",
      ),
    ) +
    '<div class="split">' +
    box(comb) +
    box(builder ? edit : advice) +
    "</div>" +
    box(
      line(
        "<h2>" + t("Состав|Composition") + "</h2>",
        link("bond", t("Расчёт прокачки →|Bond calculator →")),
        "spread",
      ) + mix,
    )
  );
}
function num(label, value, code, min = 0, max = 1e12) {
  return `<label>${label}<input type="number" min="${min}" max="${max}" value="${value}" onchange="if(this.value&&this.checkValidity()){${code};render()}else this.reportValidity()"></label>`;
}
function recipePage() {
  let name = Object.keys(recipe)[recipeIndex],
    need = Math.max(0, amount - (stock[reagent(name)] || 0) - queue),
    minutes = 0;
  function tree(x, n, d) {
    return Object.entries(recipe[x])
      .map(([k, v]) => {
        let j = +k,
          s = stockNames[j],
          diff = Math.max(0, n * v - stock[j]),
          skip = omit.has(j),
          branch = !skip && recipe[s] && diff;
        if (branch) minutes += diff * 5;
        return `<div class="ingredient ${d ? "indent" : ""}">${line(pic("i" + j, 32) + "<b>" + s + "</b>", btn(t(skip ? "Вернуть|Include" : "Исключить|Exclude"), `omit.has(${j})?omit.delete(${j}):omit.add(${j});render()`, "bare"), "spread")}${skip ? "" : line(num(t("Запас|Owned"), stock[j], `stock[${j}]=+this.value`), "<div>" + tag("Нужно|Needed") + "<h3>" + n * v + "</h3></div><div>" + tag("Не хватает|Missing") + '<h3 class="' + (diff ? "loss" : "rate") + '">' + diff + "</h3></div>", "spread") + (branch ? "<details open><summary>" + t("Рецепт|Recipe") + "</summary>" + tree(s, diff, 1) + "</details>" : "")}</div>`;
      })
      .join("");
  }
  let body = tree(name, need, 0);
  if (name !== "Gumdrops") minutes += need * 5;
  return (
    head("Расчёт рецепта|Recipe calculator") +
    '<div class="split">' +
    box(
      "<h2>" +
        t("Предмет|Item") +
        "</h2>" +
        select(
          Object.keys(recipe),
          recipeIndex,
          "recipeIndex=+this.value;queue=0;omit.clear()",
          "Recipe",
        ) +
        num(t("Цель|Target"), amount, "amount=+this.value", 1, 1000000) +
        num(
          t("В инвентаре|In stock"),
          stock[reagent(name)] || 0,
          "stock[reagent(Object.keys(recipe)[recipeIndex])]=+this.value",
        ) +
        num("Blender", queue, "queue=+this.value") +
        line(
          btn(t("Очистить|Clear"), "stock=stock.map(()=>0);queue=0;render()"),
          btn(t("Демоинвентарь|Demo stock"), "stock=[...demoStock];render()"),
          "wrap",
        ),
    ) +
    box(
      "<h2>" +
        name +
        " × " +
        need +
        "</h2>" +
        sub(
          "Blender · " +
            Math.floor(minutes / 60) +
            " h " +
            (minutes % 60) +
            " min",
        ) +
        body,
    ) +
    "</div>" +
    sub(
      "Время новых заказов без ускорений и текущей очереди.|New orders only, excluding boosts and current queue.",
    )
  );
}
function bondPage() {
  let invalid =
    groups.some(([a, b]) => b < a) || groups.reduce((s, x) => s + x[2], 0) > 50;
  let total = groups.reduce(
    (v, [a, b, n]) =>
      v +
      n *
        Math.ceil(
          (Math.max(0, bond[b - 1] - bond[a - 1]) * 10) / (100 + bonus),
        ),
    0,
  );
  return (
    head(
      "Прокачка улья|Bond calculator",
      btn(
        t("Из Hive Builder|Use builder"),
        "groups=[...new Set(hive.map(x=>x.level))].map(l=>[l,Math.min(22,l+1),hive.filter(x=>x.level===l).length]);render()",
      ),
    ) +
    '<div class="split">' +
    box(
      "<h2>" +
        t("Группы пчёл|Bee groups") +
        "</h2>" +
        groups
          .map(([a, b, n], i) =>
            line(
              num(t("С|From"), a, `groups[${i}][0]=+this.value`, 1, 22) +
                num(t("До|To"), b, `groups[${i}][1]=+this.value`, a, 22) +
                num(t("Пчёлы|Bees"), n, `groups[${i}][2]=+this.value`, 1, 50),
              btn(
                icon("close"),
                `groups.splice(${i},1);render()`,
                "bare",
                "Remove",
              ),
              "row",
            ),
          )
          .join("") +
        btn(icon("plus") + t("Группа|Group"), "groups.push([1,2,1]);render()") +
        num("Bond bonus, %", bonus, "bonus=+this.value", 0, 1000) +
        num("Treat inventory", treats, "treats=+this.value"),
    ) +
    box(
      invalid
        ? sub(
            "Проверьте уровни и лимит 50 пчёл.|Check levels and the 50 bee limit.",
          )
        : line(pic("i9", 48), "<h2>Treats</h2>") +
            sub("Всего нужно|Total needed") +
            "<strong>" +
            total.toLocaleString() +
            "</strong>" +
            sub("Осталось купить|To buy") +
            "<strong>" +
            Math.max(total - treats, 0).toLocaleString() +
            "</strong>" +
            sub(
              "Полные уровни, без частичного прогресса. Проверьте размер улья и порядок уровней.|Full levels only. Check group size and level order.",
            ) +
            link("recipe", t("К рецептам →|Recipes →"), "primary"),
    ) +
    "</div>"
  );
}

function reagent(name) {
  return name === "Glue"
    ? 16
    : name === "Blue Extract"
      ? 17
      : stockNames.indexOf(name);
}
