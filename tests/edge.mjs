import assert from "node:assert/strict";
import worker from "../ops/accounts.mjs";
const url = "https://kk-stage.example.org/kk/v1/login";
const env = {
  KK_ENABLED: "1",
  KK_PUBLIC_ORIGIN: "https://kk-stage.example.org",
  KK_ORIGIN: "https://stage.invalid",
  KK_EDGE_SECRET: "x".repeat(32),
};
const request = () =>
  new Request(url, {
    method: "POST",
    body: "{}",
    headers: {
      "Content-Length": "2",
      "X-KK-Edge": "spoof",
      "X-KK-IP": "spoof",
      "CF-Connecting-IP": "192.0.2.1",
      Cookie: "unrelated=123; __Host-kk=" + "a".repeat(43),
    },
  });
global.fetch = async (target, { headers, body }) => {
  assert.equal(target.href, env.KK_ORIGIN + "/kk/v1/login");
  assert.equal(headers.get("x-kk-edge"), env.KK_EDGE_SECRET);
  assert.equal(headers.get("x-kk-ip"), "192.0.2.1");
  assert.equal(headers.get("cookie"), "__Host-kk=" + "a".repeat(43));
  assert.equal(body.constructor, Uint8Array);
  assert.equal(body.byteLength, 2);
  return new Response("{}", {
    headers: { "set-cookie": "ok", "cache-control": "public" },
  });
};
assert.equal((await worker.fetch(request(), {})).status, 404);
assert.equal((await worker.fetch(new Request(url + "?x=1"), env)).status, 404);
assert.equal((await worker.fetch(request(), {...env, KK_PUBLIC_ORIGIN: "https://kk.michaelswarm.site"})).status, 404);
assert.equal((await worker.fetch(request(), {...env, KK_PUBLIC_ORIGIN: "http://kk-stage.example.org"})).status, 503);
const response = await worker.fetch(request(), env);
assert.equal(response.status, 200);
assert.equal(response.headers.get("set-cookie"), "ok");
assert.equal(response.headers.get("cache-control"), "no-store");
assert.equal((await worker.fetch(request(), {...env, KK_ENABLED: 1})).status, 200);
assert.equal((await worker.fetch(request(), {...env, KK_ENABLED: "0"})).status, 404);
assert.equal((await worker.fetch(request(), {...env, KK_EDGE_SECRET: "short"})).status, 404);
global.fetch = async (target) => {
  assert.equal(target.href, env.KK_ORIGIN + "/");
  return new Response("page");
};
assert.equal(await (await worker.fetch(new Request(env.KK_PUBLIC_ORIGIN + "/?utm_source=chatgpt.com"), env)).text(), "page");
assert.equal((await worker.fetch(new Request(env.KK_PUBLIC_ORIGIN + "/?token=forbidden"), env)).status, 404);
global.fetch = async () => { throw new Error("test"); };
assert.equal((await worker.fetch(new Request(env.KK_PUBLIC_ORIGIN + "/"), env)).status, 502);
global.fetch = async (target) => {
  assert.equal(target.href, env.KK_ORIGIN + "/health");
  return new Response('{"status":"ok"}', { headers: { "content-type": "application/json" } });
};
assert.equal(
  (await worker.fetch(new Request(env.KK_PUBLIC_ORIGIN + "/health"), env)).status,
  200,
);
for (const action of ["profiles/edit", "profiles/delete", "email/start", "email/finish", "profile/card"]) {
  const target = env.KK_PUBLIC_ORIGIN + "/kk/v1/" + action;
  global.fetch = async (next) => {
    assert.equal(next.href, env.KK_ORIGIN + "/kk/v1/" + action);
    return new Response("{}");
  };
  assert.equal(
    (
      await worker.fetch(
        new Request(target, {
          method: "POST",
          body: "{}",
          headers: { "Content-Length": "2" },
        }),
        env,
      )
    ).status,
    200,
  );
}

// A browser may use chunked transfer encoding; the Worker buffers a bounded
// body and still forwards an exact byte sequence. No client Content-Length is
// trusted.
const stream = new ReadableStream({
  start(controller) {
    controller.enqueue(new TextEncoder().encode("{"));
    controller.enqueue(new TextEncoder().encode("}"));
    controller.close();
  },
});
const streamed = new Request(url, {
  method: "POST",
  body: stream,
  duplex: "half",
  headers: { Origin: env.KK_PUBLIC_ORIGIN },
});
global.fetch = async (target, { body }) => {
  assert.equal(target.href, env.KK_ORIGIN + "/kk/v1/login");
  assert.equal(body.constructor, Uint8Array);
  assert.equal(body.byteLength, 2);
  return new Response("{}");
};
assert.equal((await worker.fetch(streamed, env)).status, 200);

// A declared length that does not match the actual stream is rejected before
// the backend is contacted.
global.fetch = async () => {
  throw new Error("mismatched body reached backend");
};
const mismatched = new Request(url, {
  method: "POST",
  body: "{}",
  headers: { "Content-Length": "3" },
});
assert.equal((await worker.fetch(mismatched, env)).status, 413);

for (const name of ["app.js", "app.css", "Appearance.jpg", "Modal.jpg", "Palette.jpg"]) {
  global.fetch = async target => {
    assert.equal(target.href, env.KK_ORIGIN + "/w1/" + name);
    return new Response("asset");
  };
  assert.equal((await worker.fetch(new Request(env.KK_PUBLIC_ORIGIN + "/w1/" + name),env)).status,200);
}
for (const path of ["/w1/private/foo.png", "/w1/app.js?debug=1","/w1/app.js.map"]) {
  assert.equal((await worker.fetch(new Request(env.KK_PUBLIC_ORIGIN + path),env)).status,404);
}

const live = (name) => new Request(env.KK_PUBLIC_ORIGIN + "/kk/v2/" + name,{
  method:"POST",body:"{}",headers:{Cookie:"__Host-kk="+"a".repeat(43),Authorization:"Bearer synthetic"}
});
assert.equal((await worker.fetch(live("batches"),env)).status,404);
const lab={...env,KK_W2_LAB:"1"};
global.fetch=async (target,{headers})=>{
  const native=target.pathname==="/kk/v2/batches";
  assert.equal(headers.has("cookie"),!native);
  assert.equal(headers.has("authorization"),native);
  return new Response("{}");
};
for (const name of ["batches","latest"]) assert.equal((await worker.fetch(live(name),lab)).status,200);
assert.equal((await worker.fetch(live("unknown"),lab)).status,404);
for(const [name,max] of [["batches",131072],["latest",65536]]) {
  for(const size of [max,max+1]) {
    const req = new Request(live(name),{body:" ".repeat(size)});
    assert.equal((await worker.fetch(req,lab)).status,size===max?200:413);
  }
}
const pilot={...env,KK_W2_PILOT:"1"};
for (const name of ["batches","latest"]) assert.equal((await worker.fetch(live(name),pilot)).status,200);
global.fetch=async ()=>Response.json({error:"resync"},{status:412});
assert.equal((await worker.fetch(live("batches"),pilot)).status,412);

global.fetch = async (_, {headers}) => {
  assert.equal(headers.has("cookie"), false);
  return new Response("export default {}", {headers:{"content-type":"text/javascript","set-cookie":"bad"}});
};
const artRequest = new Request(env.KK_PUBLIC_ORIGIN + "/w1/art-1234abcdefgh5678.js",{
  headers:{cookie:"__Host-kk="+"a".repeat(43)}
});
const chunk = await worker.fetch(artRequest,env);
assert.equal(chunk.headers.has("set-cookie"), false);
assert.match(chunk.headers.get("cache-control"), /immutable/);
assert.equal((await worker.fetch(new Request(artRequest.url+"?x=1"),env)).status,404);

const releaseUrl = env.KK_PUBLIC_ORIGIN + "/kk/releases/" + "a".repeat(32) + ".lua";
global.fetch = async (_, {headers}) => {
  assert.equal(headers.has("cookie"), false);
  assert.equal(headers.has("authorization"), false);
  return new Response("return 1", {headers:{"content-type":"text/plain","set-cookie":"bad"}});
};
const release = await worker.fetch(new Request(releaseUrl, {
  headers:{cookie:"__Host-kk="+"a".repeat(43), authorization:"Bearer test"}
}),env);
assert.equal(await release.text(), "return 1");
assert.equal(release.headers.has("set-cookie"), false);
assert.equal(release.headers.get("cache-control"), "no-store");
assert.equal((await worker.fetch(new Request(releaseUrl+"?raw"),env)).status,404);
assert.equal((await worker.fetch(new Request(releaseUrl+".js"),env)).status,404);
