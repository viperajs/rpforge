import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

// The tests run on the client's source; the build compiles it into
// dist/checker-client, which package.json's "#checker-client" import points at.
export default defineConfig({
  resolve: {
    alias: {
      "#checker-client": fileURLToPath(new URL("../checker-client/src/index.ts", import.meta.url)),
    },
  },
});
