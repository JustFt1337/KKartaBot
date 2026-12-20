import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";

// Adapt the pinned Node wasm-bindgen wrapper at build time. The worker has
// no network access and is loaded only for a local owner build.
export function workerSource() {
  const entry = createRequire(import.meta.url).resolve("darklua-wasm");
  const file = name => readFileSync(join(dirname(entry), name));
  const glue = readFileSync(entry, "utf8")
    .replace("const { TextDecoder, TextEncoder } = require(`util`);", "")
    .replace(/const path = require\('path'\).*\s+const bytes = require\('fs'\).*;/,
      () => 'const bytes = Uint8Array.from(atob("' +
        file("darklua_wasm_bg.wasm").toString("base64") + '"), c => c.charCodeAt(0));');
  if (glue.includes("require(")) throw Error("Unexpected darklua-wasm wrapper");
  return `/* ${file("LICENSE")} */
"use strict";
const module = { exports: {} };
const process = { uptime: () => performance.now() / 1000 };
${glue}
self.onmessage = ({ data }) => {
  try {
    // Reserve all original names, including undeclared globals, to avoid shadowing.
    const keywords = new Set("and break do else elseif end false for function if in local nil not or repeat return then true until while".split(" "));
    const globals = [...new Set(data.match(/[A-Za-z_][A-Za-z0-9_]*/g))].filter(name => !keywords.has(name));
    const code = module.exports.process_code(data, {
      rules: [{rule:"rename_variables", include_functions:true, globals}],
      generator: "dense"
    });
    if (!code.trim() || new TextEncoder().encode(code).length > 2097152) throw Error();
    self.postMessage(code);
  } catch {
    self.postMessage(null);
  }
};`;
}
