/** Node 24+: reads only stdin; no filesystem paths, network or game integration. */
import { previewPlan, fromBeeMilestones } from "../src/progressionPlan.ts";
const mode = process.argv[2] || "preview";
if (!["preview","convert-bees"].includes(mode) || process.argv.length > 3) {
  console.error("usage: node progress.mjs {preview|convert-bees} < input.json");
  process.exitCode = 2;
} else {
  let total = 0, problem = "", input = "";
  const parts = [];
  for await (const part of process.stdin) {
    total += part.byteLength;
    if (total > 65536) { problem = "size"; break; }
    parts.push(part);
  }
  if (!problem) {
    try { input = new TextDecoder("utf-8",{fatal:true}).decode(Buffer.concat(parts)); }
    catch { problem = "utf8"; }
  }
  const r = problem ? {ok:false,code:problem} : (mode==="preview" ? previewPlan(input) : fromBeeMilestones(input));
  if (!r.ok) {
    console.error(JSON.stringify({code:r.code,...(r.at?{at:r.at}:{})})); process.exitCode = 1;
  } else if (mode==="convert-bees") {
    console.log(r.json);
  } else {
    console.log(JSON.stringify({goals:r.goals,resources:r.resources},null,2));
  }
}
