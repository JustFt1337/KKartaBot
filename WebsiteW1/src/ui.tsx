import { useEffect, useRef, useState, ReactNode } from "react";
import { paths } from "../generated/rules";
import type { Appearance, User } from "./api";
export const defaults: Appearance = {
  skin: "Native",
  theme: "system",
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
  body.dataset.skin = p.skin;
  body.dataset.theme =
    p.theme === "system"
      ? matchMedia("(prefers-color-scheme:light)").matches
        ? "light"
        : "dark"
      : p.theme;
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
}: {
  close: () => void;
  children: ReactNode;
  title: string;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    ref.current?.showModal();
  }, []);
  return (
    <dialog ref={ref} aria-label={title} onClose={close}>
      <button
        type="button"
        className="bare close"
        aria-label={t("Закрыть", "Close")}
        onClick={() => ref.current?.close()}
      >
        <Icon id="close" />
      </button>
      {children}
    </dialog>
  );
}
export function Picker({
  title,
  value,
  options,
  change,
}: {
  title: string;
  value: string;
  options: string[];
  change: (v: string) => void;
}) {
  const [open, set] = useState(false);
  return (
    <div>
      <small>{title}</small>
      <button
        type="button"
        className="pickerbtn spread"
        onClick={() => set(true)}
      >
        {value}
        <Icon id="next" />
      </button>
      {open && (
        <Modal title={title} close={() => set(false)}>
          <h2>{title}</h2>
          {options.map((x) => (
            <button
              type="button"
              key={x}
              aria-pressed={x === value}
              onClick={() => {
                change(x);
                set(false);
              }}
            >
              {x}
            </button>
          ))}
        </Modal>
      )}
    </div>
  );
}
export function Island({ create }: { create: () => HTMLElement }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const n = ref.current!;
    n.replaceChildren(create());
    return () => n.replaceChildren();
  }, [create]);
  return <div className="phase" ref={ref} />;
}
