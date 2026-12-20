import assert from "node:assert/strict";
import { runInNewContext } from "node:vm";
import { LuauState } from "luau-web";
import { workerSource } from "../lua-worker.mjs";

let output;
const self = { postMessage(code) { output = code; } };
runInNewContext(workerSource(), { self, TextEncoder, TextDecoder, atob, performance });
const state = await LuauState.createAsync();
try {
  for (const data of [
    "-- private note\na=10; local longName=2; return a+longName",
    "local function longName(x: number) return function(y) return x+y end end; return longName(5)(3)",
    "local longName=2; longName += 3; return `итог {longName}`",
    "local longName={value='-- unchanged'}; return longName.value",
  ]) {
    self.onmessage({data});
    assert.ok(output);
    assert.doesNotMatch(output, /longName|private note/);
    const run = text => state.loadstring(text, "fixture", true)();
    assert.deepEqual(await run(output), await run(data));
  }
  self.onmessage({data:"local = "});
  assert.equal(output, null);
} finally { state.destroy(); }
