// The site's own colours and type, read from frontend-react at build time: the
// CSS variables of src/index.css :root, the gradient of .text-gradient and the
// display family of tailwind.config.ts. Nothing here is a copy that can drift.
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { join } from 'node:path';
import { paths } from './env.mjs';

const require = createRequire(import.meta.url);

function cssVars() {
  const css = readFileSync(join(paths.frontend, 'src', 'index.css'), 'utf8');
  const root = /:root\s*\{([^}]*)\}/.exec(css);
  if (!root) throw new Error('theme: frontend-react/src/index.css has no :root block');
  const vars = {};
  for (const m of root[1].matchAll(/(--[\w-]+)\s*:\s*([^;]+);/g)) vars[m[1]] = m[2].trim();
  const gradient = /\.text-gradient\s*\{[^}]*background:\s*(linear-gradient\([^;]+\));/.exec(css);
  return { vars, gradient: gradient?.[1] };
}
function displayFamily() {
  const config = readFileSync(join(paths.frontend, 'tailwind.config.ts'), 'utf8');
  const m = /display:\s*\[\s*'([^']+)'/.exec(config);
  if (!m) throw new Error('theme: tailwind.config.ts names no display font');
  return m[1];
}

export function theme() {
  const { vars, gradient } = cssVars();
  const need = (name) => {
    if (!vars[name]) throw new Error(`theme: ${name} is not in frontend-react/src/index.css :root`);
    return vars[name];
  };
  const family = displayFamily();
  if (family !== 'Outfit') throw new Error(`theme: the site's display font is now ${family}; add its @fontsource package and update fontFaces()`);
  return {
    bg: need('--bg'),
    surface: need('--surface'),
    text: need('--text'),
    muted: need('--muted'),
    accent: need('--accent'),
    accent2: need('--accent-2'),
    line: need('--line-strong'),
    gradient: gradient || `linear-gradient(135deg, ${need('--accent')} 0%, ${need('--accent-2')} 100%)`,
    family,
  };
}

/** @font-face rules with the files inlined, so the page asks no one for a font. */
export function fontFaces() {
  const dir = join(require.resolve('@fontsource/outfit/package.json'), '..', 'files');
  return [600, 800, 900].map((weight) => {
    const data = readFileSync(join(dir, `outfit-latin-${weight}-normal.woff2`)).toString('base64');
    return `@font-face { font-family: 'Outfit'; font-weight: ${weight}; font-style: normal; src: url(data:font/woff2;base64,${data}) format('woff2'); }`;
  }).join('\n');
}

export function logoDataUrl() {
  return `data:image/png;base64,${readFileSync(paths.logo).toString('base64')}`;
}
