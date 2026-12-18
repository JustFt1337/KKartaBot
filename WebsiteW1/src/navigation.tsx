import { Fragment, useState } from "react";
import { titles } from "../generated/rules";
import { Icon, t, Modal } from "./ui";
import { User, allowed } from "./api";
export const titleOf = (id: string) => {
  if (id === "progression") return t("Студия прогрессии", "Progression Studio");
  const [ru, en] = titles[id as keyof typeof titles]?.split("|") || [id];
  return t(ru, en || ru);
};
export function AccountLinks({ u }: { u: User }) {
  return (
    <>
      {Object.entries({
        profiles: t("Профили", "Profiles"),
        devices: t("Устройства", "Devices"),
        license: t("Лицензия", "License"),
        security: t("Безопасность", "Security"),
        stats: t("Отчёты", "Reports"),
        "#member": t("Участники", "Members"),
        ...(allowed(u) ? { admin: "Administration" } : {}),
      }).map(([id, name]) => (
        <a key={id} href={"/" + id}>
          {name}
        </a>
      ))}
    </>
  );
}
export function Navigation({
  current = "",
  close,
}: {
  current?: string;
  close?: () => void;
}) {
  return (
    <>
      {[
        "dash",
        "rank",
        "builder",
        "recipe",
        "bond",
        "progression",
        "settings",
        "home",
      ].filter(id=>import.meta.env.MODE !== "pilot" || ["dash","settings","home"].includes(id)).map((id, i) => (
        <Fragment key={id}>
          {i === 0 ? (
            <small>Workspace</small>
          ) : i === 1 && id !== "settings" ? (
            <small>{t("Инструменты", "Game tools")}</small>
          ) : id === "settings" ? (
            <small>{t("Профиль", "Profile")}</small>
          ) : null}
          <a
            href={
              id === "dash"
                ? "/account"
                : id === "settings"
                  ? "/settings"
                  : id === "home"
                    ? "/"
                    : "/#" + id
            }
            onClick={close}
            className={
              id === current ||
              (current === "player" && id === "rank") ||
              (current === "overview" && id === "dash") ||
              (current === "advisor" && id === "builder")
                ? "active"
                : ""
            }
          >
            <Icon id={id === "progression" ? "table" : id} />
            {id === "builder" ? "Hive Lab" : titleOf(id)}
          </a>
        </Fragment>
      ))}
    </>
  );
}
export function Menu({ current }: { current?: string }) {
  const [open, set] = useState(false);
  return (
    <>
      <button
        className="bare mobile"
        aria-label="Menu"
        onClick={() => set(true)}
      >
        <Icon id="menu" />
      </button>
      {open && (
        <Modal title={t("Меню", "Menu")} close={() => set(false)}>
          <Navigation current={current} close={() => set(false)} />
        </Modal>
      )}
    </>
  );
}
