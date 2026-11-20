import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

// "#checker-client" is the shared client's TypeScript source, here, in
// tsconfig.json's paths and in esbuild.mjs, which bundles it into dist/index.js.
export default defineConfig({
  resolve: {
    alias: {
      "#checker-client": fileURLToPath(new URL("../checker-client/src/index.ts", import.meta.url)),
    },
  },
});
