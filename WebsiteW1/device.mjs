// Test host for the unmodified Device module from the configured PR #42 bundle.
// Only comparison URLs leave this process. No token, password or cookie logging.
import { LuauState } from "luau-web";
import { readFileSync } from "node:fs";
import { request } from "node:https";
import { createInterface } from "node:readline";
import assert from "node:assert/strict";
const origin = "https://127.0.0.1:18443";
const bundle = readFileSync(process.argv[2], "utf8");
const source = bundle
  .split("local Device = (function()\n")[1]
  .split("\nend)()")[0];
assert(source.includes('local site = "' + origin + '"'));
const ca = readFileSync(process.argv[3]);
let status, body;
function send(url, payload, auth) {
  assert(
    [
      origin + "/kk/v1/pair",
      origin + "/kk/v1/pair/poll",
      origin + "/kk/v1/device",
    ].includes(url),
  );
  return new Promise((resolve, reject) => {
    const req = request(
      url,
      {
        ca,
        method: "POST",
        agent: false,
        headers: {
          "Content-Type": "application/json",
          ...(auth ? { Authorization: auth } : {}),
        },
      },
      (res) => {
        let raw = "";
        res.on("data", (d) => (raw += d));
        res.on("end", () => {
          status = res.statusCode;
          body = JSON.parse(raw);
          resolve(raw);
        });
      },
    );
    req.on("error", reject);
    req.end(payload);
  });
}
function entries(path) {
  return path ? path.split("/").reduce((o, k) => o[k], body) : body;
}
const lines = createInterface({ input: process.stdin })[Symbol.asyncIterator]();
const state = await LuauState.createAsync({
  send,
  status: () => status,
  encode: (value) => JSON.stringify({ device_code: value }),
  count: (p) => Object.keys(entries(p)).length,
  keyAt: (p, i) => Object.keys(entries(p))[i],
  value: (p) => entries(p),
  nested: (p) => !!entries(p) && typeof entries(p) === "object",
  signal: async (s) => {
    console.log(s);
    assert.equal((await lines.next()).value, "continue");
  },
});
try {
  await state.loadstring(
    `
 local Device=(function()
 ${source}
 end)()
 local function decode(p)
   local t={}
   for i=0,count(p)-1 do
     local k=keyAt(p,i)
     local path=if p=="" then k else p.."/"..k
     local key=if tonumber(k) then tonumber(k)+1 else k
     t[key]=if nested(path) then decode(path) else value(path)
   end
   return t
 end
 local host={request=function(r)
   assert(r.Method=="POST" and r.Redirect==false)
   local raw=send(r.Url,r.Body,r.Headers.Authorization)
   return {StatusCode=status(),Body=raw}
 end}
 local http={JSONEncode=function(_,data) return encode(data.device_code) end,
 JSONDecode=function() return decode("") end}
 local d=Device(host,http)
 local pair=assert(d.begin())
 signal(d.link("pair",pair.user_code))
 local token=assert(d.poll(pair.device_code))
 d.accept(token,false)
 local account=assert(d.check())
 assert(account.username=="MiraBee" and account.license.status=="active")
 signal("authorized")
 local data,_,code,denied=d.check()
 assert(not data and code=="device_revoked" and denied)
 `,
    "Phase A HTTPS",
    true,
  )();
  console.log("revoked");
} finally {
  state.destroy();
  process.stdin.destroy();
}
