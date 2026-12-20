import { workerSource } from "./lua-worker.mjs";
import { readFileSync } from "node:fs";
import { defineConfig } from "vite";
export default defineConfig(({mode}) => ({
  // Pilot bundles cannot resolve either experimental entry or their transitive imports.
  plugins: [{
    name: "local-lua-build",
    generateBundle() {
      this.emitFile({type:"asset", fileName:"lua-worker.js", source:workerSource()});
    }
  }, mode === "pilot" && {
    name: "account-only",
    enforce: "pre",
    resolveId(id, importer) {
      if (importer?.endsWith("/src/main.tsx") && ["./games","./progressionPanel"].includes(id))
        return "\0disabled-tools";
    },
    load(id) {
      if (id === "\0disabled-tools") return "export const Games = () => null, ProgressionPreviewPanel = Games";
    },
    generateBundle(_, bundle) {
      for (const item of Object.values(bundle))
        if (item.type === "chunk" && Object.keys(item.modules).some(m=>/\/(games|hive[^/]*|progression[^/]*)\.tsx?$|@xyflow/.test(m)))
          throw Error("Experimental dependency in pilot");
    }
  }],
  base: "/w1/",
  build: {
    outDir: "../kk/w1",
    emptyOutDir: true,
    rollupOptions: {
      output: {
          entryFileNames: "app.js", assetFileNames: "app.[ext]",
          chunkFileNames: "[name]-[hash:16].js",
          manualChunks(id) {
            // One immutable, same-origin module for all licensed images.
            if (id.endsWith("/generated/images.json") && readFileSync(id, "utf8").trim() !== "{}")
              return "art";
          },
        },
    },
  },
}));
