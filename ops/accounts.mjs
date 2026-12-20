// Separate disabled Worker for the Phase A staging origin. Never forward a client edge credential.
const pages = new Set(
  "/ /health /login /register /verify /recover /account /license /activate /profiles /devices /pair /security /stats /settings /admin /terms /privacy /style.css /app.js /w1/app.js /w1/lua-worker.js /w1/app.css /w1/Appearance.jpg /w1/Modal.jpg /w1/Palette.jpg /kk/stats/registry /kk/stats/preferences /kk/v1/csrf".split(
    " ",
  ),
);
const actions = new Set(
  "login logout logout-all me sessions/revoke password profile/card email/start email/finish deletion settings register/start register/finish recover/start recover/finish telegram/login/start telegram/login/finish telegram/link/start telegram/link/finish telegram/unlink profiles profiles/edit profiles/delete assign devices/edit revoke activate trial pair pair/poll pair/inspect pair/decision device device/logout stats stats/configure admin admin/preview pilot/import scripts/list scripts/write".split(
    " ",
  ),
);
// Log only fixed diagnostic codes, never URLs, headers, cookies or secrets.
function reject(reason, status = 404) {
  console.warn("KK edge: " + reason);
  return new Response(null, { status, headers: { "cache-control": "no-store" } });
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    let publicOrigin;
    try {
      publicOrigin = new URL(env.KK_PUBLIC_ORIGIN);
      if (publicOrigin.protocol !== "https:" || publicOrigin.origin !== env.KK_PUBLIC_ORIGIN)
        return reject("invalid_public_origin", 503);
    } catch {
      return reject("missing_public_origin");
    }
    const path = url.pathname;
    const native = /^\/kk\/v2\/(diagnostic-permissions|permissions|sessions|batches|end|incidents)$/.test(path);
    const owner = /^\/kk\/v2\/(preferences|consent|latest|sessions-list|range|snapshots|reports|erase|export)$/.test(path);
    const art = /^\/w1\/art-[A-Za-z0-9_-]{16}\.js$/.test(path);
    const release = /^\/kk\/releases\/[0-9a-f]{32}\.lua$/.test(path);
    const allow =
      (request.method === "POST" && (env.KK_W2_LAB === "1" || env.KK_W2_PILOT === "1") && (native || owner)) ||
      (request.method === "GET" && (pages.has(path) || art || release)) ||
      (request.method === "POST" &&
        (path === "/kk/stats" ||
          (path.startsWith("/kk/v1/") && actions.has(path.slice(7)))));
    if (env.KK_ENABLED !== "1" && env.KK_ENABLED !== 1)
      return reject("disabled");
    if (typeof env.KK_EDGE_SECRET !== "string" || env.KK_EDGE_SECRET.length < 32)
      return reject("edge_secret_missing_or_short");
    if (url.origin !== publicOrigin.origin)
      return reject("public_origin_mismatch");
    if (!allow) return reject("route_not_allowed");
    // Discard tracking parameters only on browser pages; never forward them.
    const trackingOnly = request.method === "GET" && !path.startsWith("/kk/") && !path.startsWith("/w1/")
      && path !== "/style.css" && path !== "/app.js"
      && [...url.searchParams.keys()].every(k => /^utm_(source|medium|campaign|term|content|id)$/.test(k));
    if (url.search && !trackingOnly) return reject("query_not_allowed");
    let origin;
    try {
      origin = new URL(env.KK_ORIGIN);
    } catch {
      return reject("missing_backend_origin", 503);
    }
    if (
      origin.protocol !== "https:" ||
      origin.origin === url.origin ||
      origin.username ||
      origin.password || origin.pathname !== "/" || origin.search || origin.hash
    )
      return reject("invalid_backend_origin", 503);
    if (request.headers.has("content-encoding"))
      return new Response(null, { status: 415 });
    let body;
    if (request.method === "POST") {
      const limit = path === "/kk/v1/scripts/write" ? 6291456 :
        path === "/kk/stats" ? 524288 :
        path === "/kk/v2/batches" ? 131072 : path === "/kk/v2/latest" ? 65536 : 16384;
      const declaredHeader = request.headers.get("content-length");
      const declared = declaredHeader === null ? null : Number(declaredHeader);
      if (
        declared !== null &&
        (!Number.isInteger(declared) || declared <= 0 || declared > limit)
      )
        return new Response(null, { status: 413 });
      if (!request.body) return new Response(null, { status: 413 });
      const reader = request.body.getReader();
      const chunks = [];
      let size = 0;
      try {
        while (true) {
          const { done, value } = await reader.read();
          if (done) break;
          size += value.byteLength;
          if (size > limit) {
            await reader.cancel().catch(() => {});
            return new Response(null, { status: 413 });
          }
          chunks.push(value);
        }
      } catch {
        return reject("request_body_failed", 400);
      }
      if (size === 0 || (declared !== null && declared !== size))
        return new Response(null, { status: 413 });
      body = new Uint8Array(size);
      let offset = 0;
      for (const chunk of chunks) {
        body.set(chunk, offset);
        offset += chunk.byteLength;
      }
    }
    const headers = new Headers({
      "X-KK-Edge": env.KK_EDGE_SECRET,
      "X-KK-IP": request.headers.get("cf-connecting-ip") || "unknown",
    });
    for (const k of ["origin", "x-csrf", "authorization", "content-type"])
      if (path !== "/w1/lua-worker.js" && !release && (!native || k === "authorization" || k === "content-type") && (!owner || k !== "authorization") && request.headers.has(k)) headers.set(k, request.headers.get(k));
    const cookie = (request.headers.get("cookie") || "")
      .split(/;\s*/)
      .find((x) => /^__Host-kk=[\w-]{43}$/.test(x));
    if (path !== "/w1/lua-worker.js" && !release && cookie && !native && !art) headers.set("cookie", cookie);
    let r;
    try {
      r = await fetch(new URL(path, origin), {
      method: request.method,
      headers,
      ...(body ? { body } : {}),
      redirect: "manual",
      cache: "no-store",
      });
    } catch {
      return reject("backend_fetch_failed", 502);
    }
    if (r.status === 404) console.warn("KK edge: backend_returned_404");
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
      "x-robots-tag",
    ])
      if (r.headers.has(k)) out.set(k, r.headers.get(k));
    if (release || path === "/w1/lua-worker.js") out.delete("set-cookie");
    if (art) {
      out.delete("set-cookie");
      if (r.status === 200 && /^text\/javascript(?:;|$)/i.test(out.get("content-type") || ""))
        out.set("cache-control", "public, max-age=31536000, immutable");
    }
    return new Response(r.body, { status: r.status, headers: out });
  },
};
