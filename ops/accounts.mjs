// Separate disabled Worker for the Phase A staging origin. Never forward a client edge credential.
const pages = new Set(
  "/ /login /register /verify /recover /account /license /activate /profiles /devices /pair /security /stats /settings /admin /terms /privacy /style.css /app.js /kk/stats/registry /kk/stats/preferences /kk/v1/csrf".split(
    " ",
  ),
);
const actions = new Set(
  "login logout logout-all me sessions/revoke password deletion settings register/start register/finish recover/start recover/finish telegram/login/start telegram/login/finish telegram/link/start telegram/link/finish telegram/unlink profiles assign revoke activate trial pair pair/poll pair/inspect pair/decision device device/logout stats stats/configure admin admin/preview pilot/import".split(
    " ",
  ),
);
export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    let publicOrigin;
    try {
      publicOrigin = new URL(env.KK_PUBLIC_ORIGIN);
      if (publicOrigin.protocol !== "https:" || publicOrigin.origin !== env.KK_PUBLIC_ORIGIN)
        return new Response(null, { status: 503 });
    } catch {
      return new Response(null, { status: 404 });
    }
    const path = url.pathname;
    const allow =
      (request.method === "GET" && pages.has(path)) ||
      (request.method === "POST" &&
        (path === "/kk/stats" ||
          (path.startsWith("/kk/v1/") && actions.has(path.slice(7)))));
    if (
      env.KK_ENABLED !== "1" ||
      !env.KK_EDGE_SECRET ||
      env.KK_EDGE_SECRET.length < 32 ||
      url.origin !== publicOrigin.origin ||
      url.search ||
      !allow
    )
      return new Response(null, { status: 404 });
    const origin = new URL(env.KK_ORIGIN);
    if (
      origin.protocol !== "https:" ||
      origin.origin === url.origin ||
      origin.username ||
      origin.password
    )
      return new Response(null, { status: 503 });
    if (request.headers.has("content-encoding"))
      return new Response(null, { status: 415 });
    if (request.method === "POST") {
      const size = Number(request.headers.get("content-length"));
      if (!size || size > (path === "/kk/stats" ? 524288 : 16384))
        return new Response(null, { status: 413 });
    }
    const headers = new Headers({
      "X-KK-Edge": env.KK_EDGE_SECRET,
      "X-KK-IP": request.headers.get("cf-connecting-ip") || "unknown",
    });
    for (const k of ["origin", "x-csrf", "authorization", "content-type"])
      if (request.headers.has(k)) headers.set(k, request.headers.get(k));
    const cookie = (request.headers.get("cookie") || "")
      .split(/;\s*/)
      .find((x) => /^__Host-kk=[\w-]{43}$/.test(x));
    if (cookie) headers.set("cookie", cookie);
    const r = await fetch(new URL(path, origin), {
      method: request.method,
      headers,
      body: request.body,
      redirect: "manual",
      cache: "no-store",
    });
    if (r.status >= 300 && r.status < 400)
      return new Response(null, { status: 502 });
    const out = new Headers({ "cache-control": "no-store" });
    for (const k of [
      "set-cookie",
      "content-type",
      "retry-after",
      "referrer-policy",
      "content-security-policy",
      "strict-transport-security",
      "x-content-type-options",
    ])
      if (r.headers.has(k)) out.set(k, r.headers.get(k));
    return new Response(r.body, { status: r.status, headers: out });
  },
};
