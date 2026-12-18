import { createPortal } from "react-dom";
import { useLayoutEffect, useRef, useState, ReactNode } from "react";
import { paths } from "../generated/rules";
import type { Appearance, User } from "./api";
export const defaults: Appearance = {
  skin: "Native",
  theme: "dark",
  numbers: "auto",
  motion: false,
  hives: false,
  statistics: false,
  collections: false,
};
export function prefs(u?: User | null): Appearance {
  let p = u?.appearance;
  if (!u)
    try {
      p = JSON.parse(localStorage.getItem("kk-theme") || "null");
    } catch {}
  return p
    ? {
        ...p,
        motion: !!p.motion,
        hives: !!p.hives,
        statistics: !!p.statistics,
        collections: !!p.collections,
      }
    : defaults;
}
let en = localStorage.getItem("kk-lang") === "en";
export const t = (ru: string, eng: string) => (en ? eng : ru);
export function language(lang: string) {
  en = lang === "en";
  document.documentElement.lang = en ? "en" : "ru";
  localStorage.setItem("kk-lang", document.documentElement.lang);
}
export function apply(p: Appearance) {
  const body = document.body;
  // Legacy preferences remain readable and round-trip for old clients.
  // W1 has one effective appearance; system light mode never changes it.
  body.dataset.skin = "Native";
  body.dataset.theme = "dark";
  body.classList.toggle("still", p.motion);
}
export function Icon({ id }: { id: string }) {
  return (
    <svg
      width="18"
      height="18"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden
    >
      <path d={paths[id as keyof typeof paths] || paths.dash} />
    </svg>
  );
}
export const Brand = () => (
  <a href="/" className="brand">
    KARTA
  </a>
);
export const MapLines = () => (
  <svg
    className="map"
    viewBox="0 0 900 440"
    preserveAspectRatio="xMidYMid slice"
    fill="none"
    stroke="currentColor"
    aria-hidden
  >
    {Array.from({ length: 44 }, (_, i) => (
      <path
        key={i}
        transform={"translate(" + (i * 11 - 260) + " " + (i * 8 - 180) + ")"}
        d="M-50 455C130 190 190 500 355 277S740 371 750 71S995 115 1080 -80"
      />
    ))}
  </svg>
);
export function Modal({
  close,
  children,
  title,
  anchor,
}: {
  close: () => void;
  children: ReactNode;
  title: string;
  anchor?: HTMLButtonElement | null;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useLayoutEffect(() => {
    const dialog = ref.current!;
    dialog.showModal();
    if (
      anchor &&
      title !== "Bee" &&
      matchMedia("(min-width:760px) and (min-height:580px)").matches
    ) {
      const r = anchor.getBoundingClientRect(),
        below = innerHeight - r.bottom - 20,
        above = r.top - 20,
        space = Math.max(above, below);
      if (space > 340) {
        const w = Math.min(innerWidth - 32, Math.max(r.width, 340));
        Object.assign(dialog.style, {
          margin: "0",
          width: w + "px",
          left: Math.max(16, Math.min(r.left, innerWidth - w - 16)) + "px",
          top: below >= above ? r.bottom + 5 + "px" : "auto",
          bottom: above > below ? innerHeight - r.top + 5 + "px" : "auto",
        });
        dialog.querySelector<HTMLElement>(".choice-body")!.style.maxHeight =
          space - 90 + "px";
      }
    }
    return () => {
      dialog.close();
    };
  }, []);
  return createPortal(
    <dialog
      ref={ref}
      aria-label={title}
      onClose={close}
      onPointerDown={(e) => {
        const r = e.currentTarget.getBoundingClientRect();
        if (
          e.target === e.currentTarget &&
          (e.clientX < r.left ||
            e.clientX > r.right ||
            e.clientY < r.top ||
            e.clientY > r.bottom)
        )
          e.currentTarget.close();
      }}
    >
      <button
        type="button"
        className="bare close"
        aria-label={t("Закрыть", "Close")}
        onClick={() => ref.current?.close()}
      >
        <Icon id="close" />
      </button>
      {children}
    </dialog>,
    document.body,
  );
}
export function Tabs({
  labels,
  index,
  change,
  groupLabel,
}: {
  groupLabel?: string;
  labels: string[];
  index: number;
  change: (i: number) => void;
}) {
  return (
    <div className="tabs" role={groupLabel ? "group" : undefined} aria-label={groupLabel}>
      {labels.map((x, i) => (
        <button
          type="button"
          className={index === i ? "on" : ""}
          aria-pressed={groupLabel ? index === i : undefined}
          key={x}
          onClick={() => change(i)}
        >
          {x}
        </button>
      ))}
    </div>
  );
}
type Info = {
  icon?: ReactNode;
  detail?: string;
  rarity?: string;
  color?: string;
};
export function Picker({
  title,
  value,
  options,
  change,
  info = [],
  disabled = false,
}: {
  disabled?: boolean;
  title: string;
  value: string;
  options: string[];
  change: (v: string, index: number) => void;
  info?: Info[];
}) {
  const trigger = useRef<HTMLButtonElement>(null),
    search = useRef<HTMLInputElement>(null),
    [open, set] = useState(false),
    [query, filter] = useState(""),
    [filters, toggle] = useState<string[]>([]),
    [cursor, move] = useState(-1);
  const current = options.indexOf(value),
    searchable = options.length > 8 || title === "Beequip";
  const keys = title === "Bee" ? (["rarity", "color"] as const) : ([] as const);
  const visible = options
    .map((_, i) => i)
    .filter(
      (i) =>
        options[i].toLowerCase().includes(query.trim().toLowerCase()) &&
        keys.every((k) => {
          const choices = filters.filter((x) => x.startsWith(k + ":"));
          return !choices.length || choices.includes(k + ":" + info[i]?.[k]);
        }),
    );
  const active = visible.includes(cursor) ? cursor : visible[0];
  function show() {
    filter("");
    toggle([]);
    move(current);
    set(true);
  }
  function choose(i: number) {
    set(false);
    change(options[i], i);
    trigger.current?.focus({ preventScroll: true });
  }
  useLayoutEffect(() => {
    if (
      open &&
      searchable &&
      (matchMedia("(pointer:fine)").matches ||
        trigger.current?.matches(":focus-visible"))
    )
      search.current?.focus();
  }, [open]);
  useLayoutEffect(() => {
    if (!open) return;
    const item = document.getElementById("opt-" + active);
    item?.scrollIntoView({ block: "nearest" });
    if (!searchable) item?.focus();
  }, [active, open, query, filters]);
  return (
    <>
      <button
        disabled={disabled}
        ref={trigger}
        type="button"
        className="select"
        aria-label={title}
        aria-haspopup="dialog"
        aria-expanded={open}
        onClick={show}
        onKeyDown={(e) => {
          if (["ArrowUp", "ArrowDown"].includes(e.key)) {
            e.preventDefault();
            show();
          }
        }}
      >
        {info[current]?.icon}
        <span>{value || "—"}</span>
        <Icon id="next" />
      </button>
      {open && (
        <Modal anchor={trigger.current} title={title} close={() => set(false)}>
          <h2 id="choice-title">{title}</h2>
          <div
            className="choice-body"
            onKeyDown={(e) => {
              if (
                (e.target as HTMLElement).hasAttribute("data-filter") ||
                !visible.length
              )
                return;
              if (e.key === "Enter") {
                e.preventDefault();
                choose(active);
                return;
              }
              const pos = visible.indexOf(active),
                next: Record<string, number> = {
                  ArrowDown: pos + 1,
                  ArrowUp: pos - 1,
                  Home: 0,
                  End: visible.length - 1,
                };
              if (
                !Object.hasOwn(next, e.key) ||
                (searchable && ["Home", "End"].includes(e.key))
              )
                return;
              e.preventDefault();
              move(
                visible[Math.max(0, Math.min(next[e.key], visible.length - 1))],
              );
            }}
          >
            {searchable && (
              <input
                ref={search}
                role="combobox"
                aria-controls="options"
                aria-expanded="true"
                aria-autocomplete="list"
                aria-activedescendant={
                  active === undefined ? undefined : "opt-" + active
                }
                aria-label={t("Поиск", "Search")}
                placeholder={t("Поиск", "Search")}
                type="search"
                value={query}
                onChange={(e) => {
                  filter(e.target.value);
                  move(-1);
                }}
              />
            )}
            {keys.map((k) => (
              <div key={k} className="filters" role="group" aria-label={k}>
                {Array.from(new Set(info.map((x) => x[k]))).map((x) => {
                  const id = k + ":" + x,
                    pressed = filters.includes(id);
                  return (
                    <button
                      type="button"
                      key={id}
                      data-filter={k}
                      aria-pressed={pressed}
                      onClick={() => {
                        toggle(
                          pressed
                            ? filters.filter((y) => y !== id)
                            : [...filters, id],
                        );
                        move(-1);
                      }}
                    >
                      {x}
                    </button>
                  );
                })}
              </div>
            ))}
            <div role="listbox" id="options" aria-labelledby="choice-title">
              {visible.map((i) => (
                <button
                  type="button"
                  key={i}
                  role="option"
                  id={"opt-" + i}
                  tabIndex={-1}
                  aria-selected={i === current}
                  className={active === i ? "cursor" : ""}
                  onClick={() => choose(i)}
                >
                  {info[i]?.icon}
                  <span>
                    {options[i]}
                    {info[i]?.detail && <small>{info[i].detail}</small>}
                  </span>
                </button>
              ))}
              {!visible.length && <p>{t("Нет вариантов", "No matches")}</p>}
            </div>
          </div>
        </Modal>
      )}
    </>
  );
}
// Keep Phase A's original field, native validation, FormData and change handler.
export function Island({ create }: { create: () => HTMLElement }) {
  const ref = useRef<HTMLDivElement>(null);
  const [fields, setFields] = useState<HTMLSelectElement[]>([]);
  useLayoutEffect(() => {
    const root = ref.current!;
    root.replaceChildren(create());
    const sync = () => {
      const next = Array.from(root.querySelectorAll("select"));
      next.forEach((el) => {
        el.hidden = true;
      });
      setFields(next);
    };
    sync();
    const observer = new MutationObserver((records) => {
      if (records.some((r) => !(r.target as Element).closest?.(".select")))
        sync();
    });
    observer.observe(root, {
      childList: true,
      subtree: true,
      attributes: true,
      attributeFilter: ["disabled"],
    });
    root.addEventListener("change", sync);
    return () => {
      observer.disconnect();
      root.removeEventListener("change", sync);
      root.replaceChildren();
    };
  }, [create]);
  return (
    <>
      <div className="phase" ref={ref} />
      {fields.map(
        (field, i) =>
          field.parentElement &&
          createPortal(
            <Picker
              title={field.parentElement.firstChild?.textContent || field.name}
              disabled={field.disabled}
              options={Array.from(field.options, (o) => o.text)}
              value={field.selectedOptions[0]?.text || ""}
              change={(_, index) => {
                field.selectedIndex = index;
                field.dispatchEvent(new Event("change", { bubbles: true }));
              }}
            />,
            field.parentElement,
            field.name + i,
          ),
      )}
    </>
  );
}
