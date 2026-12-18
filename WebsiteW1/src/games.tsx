import { HiveOverview, LabNav } from "./hiveAtlas";
import { HiveTransfer } from "./hiveTransfer";
import { AdvisorSources } from "./advisorPanel";
import { Picture } from "./picture";
import { BondPanel, useBondPlanner } from "./bondPanel";
import { CraftPanel, useCraftPlanner } from "./craftPanel";
import { Rankings } from "./ranks";
import { Icon, Modal } from "./ui";
import { sample } from "../generated/rules";
import { imageFor } from "./assets";
import { useEffect, useReducer, useState, CSSProperties } from "react";
import {
  bees,
  bond,
  mutations,
  compatibleGear,
  coordinates,
  rarityFill,
  assetByKey,
} from "../generated/rules";
import { t, Picker } from "./ui";
import type { User } from "./api";
import { HiveCompare } from "./hiveComparePanel";
import { editDraft, startDraft, type HiveCell as Cell } from "./hiveDraft";
export function Games({ page, user }: { page: string; user: User | null }) {
  const [draft, dispatch] = useReducer(editDraft, undefined, () => startDraft(sample()));
  const {cells, selected:i} = draft.current;
  const choose = (index:number) => dispatch({type:"select",index});
  const set = (next:Cell[], index?:number) => dispatch({type:"apply",cells:next,index});
  const [baseline, setBaseline] = useState<Cell[]|null>(null);
  const [comparison,setComparison]=useState(false);
  useEffect(()=>{const open=()=>setComparison(true);window.addEventListener("hive-compare-open",open);return()=>window.removeEventListener("hive-compare-open",open)},[]);
  const bondPlanner = useBondPlanner();
  const craftPlanner = useCraftPlanner();
  const fmt = (n: number | bigint) =>
    n.toLocaleString(
      user?.appearance && user.appearance.numbers !== "auto"
        ? user.appearance.numbers
        : t("ru", "en"),
    );
  const [pending, confirmEdit] = useState<Cell[] | null>(null);
  useEffect(() => {
    const hint = document.createElement("div");
    hint.popover = "manual";
    hint.setAttribute("role", "tooltip");
    document.body.append(hint);
    const controller = new AbortController(),
      signal = controller.signal;
    const hideHint = () => hint.hidePopover?.();
    const showHint = (e: Event) => {
      const cell = (e.target as Element).closest<HTMLElement>("[data-hint]");
      if (
        !cell ||
        (e.type === "focusin" && !cell.matches(":focus-visible")) ||
        (e as PointerEvent).pointerType === "touch" ||
        document.querySelector("dialog[open]") ||
        !hint.showPopover
      )
        return;
      hint.textContent = cell.dataset.hint || "";
      hint.showPopover();
      const r = cell.getBoundingClientRect();
      hint.style.left =
        Math.max(
          8,
          Math.min(
            innerWidth - hint.offsetWidth - 8,
            r.left + (r.width - hint.offsetWidth) / 2,
          ),
        ) + "px";
      hint.style.top =
        (r.top > hint.offsetHeight + 12
          ? r.top - hint.offsetHeight - 6
          : r.bottom + 6) + "px";
    };
    for (const name of ["pointerover", "focusin"])
      document.addEventListener(name, showHint, { signal });
    for (const name of ["pointerout", "focusout", "pointerdown", "scroll"])
      document.addEventListener(name, hideHint, { signal, capture: true });
    document.addEventListener(
      "keydown",
      (e) => {
        if (e.key === "Escape") hideHint();
      },
      { signal },
    );
    return () => {
      controller.abort();
      hint.remove();
    };
  }, [page]);
  if (page === "rank" || page === "player")
    return <Rankings detail={page === "player"} />;
  if (page === "bond") return <BondPanel planner={bondPlanner} builderLevels={cells.map(c => c.level)} fmt={fmt} />;
  if (page === "recipe") return <CraftPanel planner={craftPlanner} fmt={fmt} />;
  const c = cells[i],
    none = t("Нет", "None"),
    rule = mutations.find((m) => m.key === c.mutation),
    equipment = compatibleGear(c, cells);
  function edit(d: Partial<Cell>) {
    const next = { ...c, ...d };
    const trial = cells.map((a, j) => (j === i ? next : a));
    if (
      next.equip &&
      (next.mutation !== c.mutation ||
        next.value !== c.value ||
        !compatibleGear(next, trial).some((x) => x.name === next.equip))
    ) {
      next.equip = "";
      confirmEdit(trial);
      return;
    }
    set(trial);
  }
  const count = (b: string) => cells.filter((a) => bees[a.type] === b).length;
  const name = bees[c.type],
    meta = assetByKey.get("bee:" + name + " Bee")!.meta,
    values = rule?.values(c.level, name) || [];
  const portrait = (x: string, size: number) => (
    <Picture id={"bee3d:" + x + " Bee"} size={size} />
  );
  const builder = page === "builder";
  const nav=<LabNav tab={!builder?"advisor":comparison?"comparison":"builder"} change={key=>{setComparison(key==="comparison");location.hash=key==="advisor"?"advisor":"builder"}}/>;
  if(!builder) return <>{nav}<HiveOverview cells={cells}/></>;
  if(comparison) return <>{nav}<HiveCompare cells={cells} baseline={baseline} save={setBaseline} inspect={j=>{choose(j);setComparison(false);requestAnimationFrame(()=>document.getElementById("editor")?.focus())}} train={groups=>{bondPlanner.setGroups(groups);location.hash="bond"}}/>{baseline && <button onClick={()=>setComparison(false)}>{t("Править желаемый улей","Edit target hive")} →</button>}</>;
  return (
    <>
      {nav}
      <svg width="0" height="0" aria-hidden style={{ position: "absolute" }}>
        <defs>
          {Object.entries({
            Red: [234, 75, 71],
            Blue: [91, 159, 237],
            White: [27, 42, 53],
          }).map(([team, [r, g, b]]) => (
            <filter
              key={team}
              id={"team" + team}
              colorInterpolationFilters="sRGB"
            >
              <feColorMatrix
                type="matrix"
                values={
                  r / 255 +
                  " 0 0 0 0 0 " +
                  g / 255 +
                  " 0 0 0 0 0 " +
                  b / 255 +
                  " 0 0 0 0 0 1 0"
                }
              />
            </filter>
          ))}
        </defs>
      </svg>
      <div className="line spread heading">
        <h1>Hive {builder ? "Builder" : "Advisor"}</h1>
        <button
          onClick={() => {
            set(sample(), 0);
          }}
        >
          {t("Загрузить демо", "Load demo")}
        </button>
      </div>
      <div className="split">
        <section className="hiveboard">
          <div className="comb">
            {cells.map((a, j) => {
              const { key, left, top } = coordinates(a, j),
                bee = bees[a.type],
                id = "bee:" + bee + " Bee",
                meta = assetByKey.get(id)!.meta,
                m = mutations.find((x) => x.key === a.mutation);
              const label = [
                key,
                bee + " Bee",
                "Lv. " + a.level,
                a.gift && "Gifted",
                m && m.name + " +" + a.value + m.unit,
                a.equip,
              ]
                .filter(Boolean)
                .join(" · ");
              return (
                <button
                  type="button"
                  key={key}
                  data-cell={key}
                  data-hint={label}
                  aria-label={label}
                  aria-pressed={i === j}
                  className={"cell " + (a.gift ? "gift" : "")}
                  style={
                    {
                      left: (left / 452) * 100 + "%",
                      top: (top / 1023) * 100 + "%",
                      "--fill":
                        rarityFill[meta.rarity as keyof typeof rarityFill],
                      "--number": m?.color || "#fff",
                    } as CSSProperties
                  }
                  onClick={() => {
                    choose(j);
                    requestAnimationFrame(() => {
                      const panel = document.getElementById("editor");
                      if (!panel) return;
                      panel.focus({ preventScroll: true });
                      const r = panel.getBoundingClientRect();
                      if (r.bottom > innerHeight || r.top < 0)
                        panel.scrollIntoView({ block: "start" });
                    });
                  }}
                >
                  <span className="rim">
                    <span className="plate">
                      {imageFor(id) ? (
                        <span
                          className="outline"
                          style={{
                            filter: ["Looker", "Carpenter"].includes(bee)
                              ? "none"
                              : "url(#team" + meta.color + ")",
                          }}
                        >
                          <Picture id={id} size={90} />
                        </span>
                      ) : (
                        <b>{bee.slice(0, 3)}</b>
                      )}
                    </span>
                  </span>
                  <em>{a.level}</em>
                  {a.equip && (
                    <span className="gear">
                      <Picture id={"beequip:" + a.equip} size={25} />
                    </span>
                  )}
                </button>
              );
            })}
          </div>
        </section>
        <section className="inspect" id="editor" tabIndex={-1}>
          <div className="line inspector">
            {portrait(name, 76)}
            <div>
              <h2>
                {name} Bee · {coordinates(c, i).key}
              </h2>
              <small>
                {meta.rarity} · {meta.color} · Lv. {c.level}
              </small>
            </div>
          </div>
          {c.gift && <p>Gifted · {meta.giftedBonus}</p>}
          {builder ? (
            <>
              <Picker
                title="Bee"
                options={bees}
                value={name}
                change={(_, type) => edit({ type })}
                info={bees.map((x) => {
                  const m = assetByKey.get("bee:" + x + " Bee")!.meta;
                  return {
                    rarity: m.rarity,
                    color: m.color,
                    icon: portrait(x, 34),
                    detail: m.rarity + " · " + m.color,
                  };
                })}
              />
              <p>{t("Уровень", "Level")}</p>
              <Picker
                title="Level"
                options={bond.map((_, j) => String(j + 1))}
                value={String(c.level)}
                change={(x) => edit({ level: +x })}
              />
              <label className="gift-control">
                <input
                  type="checkbox"
                  checked={c.gift}
                  onChange={(e) => edit({ gift: e.target.checked })}
                />{" "}
                Gifted
              </label>
              <p>{t("Мутация", "Mutation")}</p>
              <Picker
                title="Mutation"
                options={[none, ...mutations.map((x) => x.name)]}
                value={rule?.name || none}
                change={(_, j) => {
                  const m = mutations[j - 1];
                  if (m !== rule)
                    edit({
                      mutation: m?.key || "",
                      value: m?.values(c.level, name)[0] || 0,
                    });
                }}
                info={[
                  {},
                  ...mutations.map((m) => ({
                    icon: (
                      <i className="swatch" style={{ background: m.color }} />
                    ),
                    detail:
                      "+" +
                      m.min +
                      m.unit +
                      " … +" +
                      m.values(c.level, name).at(-1) +
                      m.unit,
                  })),
                ]}
              />
              {rule && (
                <>
                  <p>
                    {values.includes(c.value)
                      ? t("Величина", "Value")
                      : t("Сохранено", "Stored") + " · +" + c.value + rule.unit}
                  </p>
                  <Picker
                    title="Value"
                    options={values.map((v) => "+" + v + rule.unit)}
                    value={
                      values.includes(c.value) ? "+" + c.value + rule.unit : ""
                    }
                    change={(_, j) => edit({ value: values[j] })}
                  />
                </>
              )}
              <p>Beequip · {equipment.length}</p>
              <Picker
                title="Beequip"
                value={c.equip || none}
                options={[none, ...equipment.map((g) => g.name)]}
                change={(x) => edit({ equip: x === none ? "" : x })}
                info={[
                  {},
                  ...equipment.map((g) => ({
                    icon: <Picture id={"beequip:" + g.name} size={30} />,
                    detail: g.requirements,
                  })),
                ]}
              />
              {!equipment.length && (
                <p>
                  {t(
                    "Нет подходящих предметов. Проверьте уровень и лимиты.",
                    "No compatible items. Check level and limits.",
                  )}
                </p>
              )}
              <a className="primary" href="/#advisor">
                Hive Advisor →
              </a>
            </>
          ) : (
            <>
              <AdvisorSources cells={cells} />
              <div className="line spread row">
                <b>Gifted</b>
                {cells.filter((a) => a.gift).length} / {cells.length}
              </div>
              <p>
                {t(
                  "SSA и экипировка не указаны. Для выбора стадии укажите Pop Star в полной версии.",
                  "SSA and gear unknown. Stage requires Pop Star information in the full version.",
                )}
              </p>
              <a className="primary" href="/#builder">
                {t("Изменить улей", "Edit hive")}
              </a>
            </>
          )}
        </section>
      </div>
      {builder && <section className="draft-tools" aria-label={t("История черновика","Draft history")}>
        <h2>{t("История черновика", "Draft history")}</h2>
        <div className="line wrap">
          <button disabled={!draft.past.length || !!pending} onClick={() => dispatch({type:"undo"})}>{t("Отменить правку","Undo edit")}</button>
          <button disabled={!draft.future.length || !!pending} onClick={() => dispatch({type:"redo"})}>{t("Вернуть правку","Redo edit")}</button>
          <small aria-live="polite">{t("Доступно для отмены: ","Edits to undo: ")}{draft.past.length}</small>
        </div>
        <p>{t("До 40 последних правок в текущем черновике. История не хранится на сервере и сбрасывается при выходе из редактора или перезагрузке.", "Up to 40 recent edits in this draft. History is not stored on a server and resets when you leave the editor workspace or reload.")}</p>
      </section>}
      {builder && <HiveTransfer cells={cells} apply={next=>set(next)} />}
      {builder && <HiveCompare cells={cells} baseline={baseline} save={setBaseline}
        inspect={index => {
          choose(index);
          requestAnimationFrame(() => {const panel=document.getElementById("editor");panel?.focus({preventScroll:true});panel?.scrollIntoView({block:"start"});});
        }}
        train={groups => {bondPlanner.setGroups(groups);location.hash="bond";}} />}
      <section>
        <div className="line spread">
          <h2>{t("Состав", "Composition")}</h2>
          <a href="/#bond">{t("Расчёт прокачки →", "Bond calculator →")}</a>
        </div>
        {bees.filter(count).map((x) => (
          <div key={x} className="line row">
            {portrait(x, 25)}
            {x} Bee
            <span className="grow" />× {count(x)}
          </div>
        ))}
      </section>
      {pending && (
        <Modal title={c.equip} close={() => confirmEdit(null)}>
          <h2>{c.equip}</h2>
          <p>
            {t(
              "Изменение снимет предмет. Продолжить?",
              "Unequip item and continue?",
            )}
          </p>
          <div className="line wrap">
            <button onClick={() => confirmEdit(null)}>
              {t("Отмена", "Cancel")}
            </button>
            <button
              className="primary"
              onClick={() => {
                set(pending);
                confirmEdit(null);
              }}
            >
              {t("Снять", "Unequip")}
            </button>
          </div>
        </Modal>
      )}
    </>
  );
}
