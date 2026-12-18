/// <reference types="vite/client" />
import { Member } from "./member";
import { createRoot } from "react-dom/client";
import { useEffect, useState } from "react";
import { api, current, route, code, ticket, User, fragment } from "./api";
import { workflows } from "../generated/phase";
import { Authentication } from "./auth";
import { Workspace } from "./workspace";
import { Public, PublicHeader } from "./public";
import { Games } from "./games";
import { ProgressionPreviewPanel } from "./progressionPanel";
import { apply, prefs, language, t, Brand } from "./ui";
import media from "../generated/media.json";
import "../../WebsiteW0/style.css";
import "../../WebsiteW0/components.css";
import "./design.css";
for (const [weight, url] of [
  ["400", media.regular],
  ["700", media.bold],
])
  document.fonts.add(new FontFace("Inter", "url(" + url + ")", { weight }));
function App() {
  const [user, set] = useState<User | null>(),
    [failed, fail] = useState(false),
    [page, change] = useState(location.hash.slice(1));
  async function refresh() {
    const u = await current(true);
    language(u?.lang || localStorage.getItem("kk-lang") || "ru");
    apply(prefs(u));
    set(u);
  }
  useEffect(() => {
    api("csrf")
      .then(refresh)
      .catch(() => fail(true));
    const hash = () => {
      if (route !== "home" && location.hash) {
        location.reload();
        return;
      }
      change(location.hash.slice(1));
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", hash);
    return () => window.removeEventListener("hashchange", hash);
  }, []);
  if (failed)
    return (
      <main>
        <Brand />
        <section>
          <p>
            {t(
              "Сервер недоступен. Проверьте соединение.",
              "Server unavailable. Check your connection.",
            )}
          </p>
          <button onClick={() => location.reload()}>
            {t("Повторить", "Retry")}
          </button>
        </section>
      </main>
    );
  if (user === undefined) return <main aria-busy="true">KARTA …</main>;
  const flow = workflows({
    api,
    route,
    user,
    en: document.documentElement.lang === "en",
    refresh,
    pendingCode: code,
    pairTicket: ticket,
    token: fragment,
  });
  if (route === "home" && /^member(-[1-9][0-9]{8})?$/.test(page)) {
    return (
      <Workspace u={user} flow={flow}>
        {user ? (
          <Member key={page} id={page.slice(7)} flow={flow} />
        ) : (
          <a href="/login">{t("Войдите для просмотра", "Sign in to view")}</a>
        )}
      </Workspace>
    );
  }
  if (
    route === "home" &&
    ["advisor", "builder", "recipe", "bond", "rank", "player", "progression"].includes(page)
  )
    return (
      <Workspace u={user} flow={flow}>
        {import.meta.env.MODE === "pilot" ? (
          <section>
            <h1>{t("Инструмент пока недоступен", "Tool not yet available")}</h1>
            <a href="/#tools">{t("К списку инструментов", "Back to tools")}</a>
          </section>
        ) : page === "progression" ? (
          <ProgressionPreviewPanel />
        ) : (
          <Games page={page} user={user} />
        )}
      </Workspace>
    );
  if (["home", "terms", "privacy"].includes(route))
    return <Public page={page} u={user} />;
  if (
    !user ||
    user.state === "bootstrap" ||
    route === "verify" ||
    (route === "recover" && fragment)
  )
    return (
      <>
        {fragment ? (
          <header>
            <Brand />
          </header>
        ) : (
          <PublicHeader u={null} />
        )}
        <Authentication flow={flow} refresh={refresh} user={user} />
      </>
    );
  return <Workspace u={user} flow={flow} />;
}
apply(prefs());
createRoot(document.getElementById("app")!).render(<App />);
