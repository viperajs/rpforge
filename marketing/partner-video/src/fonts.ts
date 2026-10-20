import { continueRender, delayRender } from "remotion";
import inter600 from "@fontsource/inter/files/inter-latin-600-normal.woff2";
import inter800 from "@fontsource/inter/files/inter-latin-800-normal.woff2";
import inter900 from "@fontsource/inter/files/inter-latin-900-normal.woff2";
import outfit800 from "@fontsource/outfit/files/outfit-latin-800-normal.woff2";
import mono500 from "@fontsource/jetbrains-mono/files/jetbrains-mono-latin-500-normal.woff2";
import mono700 from "@fontsource/jetbrains-mono/files/jetbrains-mono-latin-700-normal.woff2";

// Fonts ship inside node_modules (OFL), so a render never needs the network.
const faces: [string, string, string][] = [
  ["Inter", inter600, "600"],
  ["Inter", inter800, "800"],
  ["Inter", inter900, "900"],
  ["Outfit", outfit800, "800"],
  ["JetBrains Mono", mono500, "500"],
  ["JetBrains Mono", mono700, "700"],
];

const handle = delayRender("Loading fonts");
Promise.all(
  faces.map(([family, url, weight]) => {
    const face = new FontFace(family, `url(${url}) format('woff2')`, { weight });
    document.fonts.add(face);
    return face.load();
  }),
)
  .then(() => continueRender(handle))
  .catch((err) => {
    console.error(err);
    continueRender(handle);
  });

export const FONT = "Inter, system-ui, sans-serif";
export const WORDMARK_FONT = "Outfit, Inter, sans-serif";
export const MONO = "'JetBrains Mono', ui-monospace, monospace";
