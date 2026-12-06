// Studio-owned build config. The build copies this adapter into <repo>/frontend/.studio-adapter,
// so bare imports resolve from the target's installed node_modules and "@/" maps to its src.
// The target's own vite.config, postcss config, .env files and public/ are never read.
import path from "node:path"
import { fileURLToPath } from "node:url"
import react from "@vitejs/plugin-react"
import { defineConfig } from "vite"

const here = path.dirname(fileURLToPath(import.meta.url))
const targetSrc = path.resolve(here, "../src")
const permissionStub = path.resolve(here, "src/stubs/useScreenButtonPermissions.ts")

export default defineConfig({
  root: here,
  base: "./",
  envDir: here,
  publicDir: false,
  plugins: [
    react(),
    {
      name: "studio-stub-api-hooks",
      enforce: "pre",
      resolveId(source, importer) {
        return /useScreenButtonPermissions$/.test(source) && importer !== permissionStub ? permissionStub : null
      },
    },
  ],
  css: { postcss: { plugins: [] } },
  resolve: {
    alias: [{ find: /^@\/(.*)$/, replacement: targetSrc + "/$1" }],
    dedupe: ["react", "react-dom"],
  },
  build: {
    outDir: process.env.STUDIO_OUT_DIR,
    emptyOutDir: true,
    sourcemap: false,
    chunkSizeWarningLimit: 5000,
  },
})
