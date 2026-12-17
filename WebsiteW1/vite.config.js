import { defineConfig } from "vite";
export default defineConfig({
  base: "/w1/",
  build: {
    outDir: "../kk/w1",
    emptyOutDir: true,
    rollupOptions: {
      output: { entryFileNames: "app.js", assetFileNames: "app.[ext]" },
    },
  },
});
