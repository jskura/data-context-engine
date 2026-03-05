import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { resolve } from "path";
import { copyFileSync, mkdirSync } from "fs";

export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
    {
      name: "copy-manifest",
      closeBundle() {
        copyFileSync("public/manifest.json", "dist/manifest.json");
        mkdirSync("dist/icons", { recursive: true });
        for (const size of ["16", "48", "128"]) {
          copyFileSync(
            `public/icons/icon-${size}.png`,
            `dist/icons/icon-${size}.png`
          );
        }
      },
    },
  ],

  build: {
    outDir: "dist",
    emptyOutDir: true,
    sourcemap: process.env.NODE_ENV === "development" ? "inline" : false,
    rollupOptions: {
      input: {
        sidepanel: resolve(__dirname, "src/sidepanel/index.html"),
        "content-main": resolve(__dirname, "src/content/main.ts"),
        "content-isolated": resolve(__dirname, "src/content/isolated.ts"),
        "service-worker": resolve(__dirname, "src/background/service-worker.ts"),
        options: resolve(__dirname, "src/options/index.html"),
      },
      output: {
        entryFileNames: (chunk) => {
          if (
            ["content-main", "content-isolated", "service-worker"].includes(
              chunk.name
            )
          ) {
            return "[name].js";
          }
          return "assets/[name]-[hash].js";
        },
        chunkFileNames: "assets/[name]-[hash].js",
        assetFileNames: "assets/[name]-[hash][extname]",
      },
    },
  },

  resolve: {
    alias: {
      "@": resolve(__dirname, "src"),
    },
  },
});
