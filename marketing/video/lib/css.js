/**
 * Compiles the site's own stylesheet for a scene.
 *
 * A scene that shows the product uses the product's markup, so it is styled by
 * frontend-react/src/index.css run through the site's Tailwind config, with
 * the scene as the only content file: the palette, type and component classes
 * are the site's as they are today, not a copy that drifts.
 */
const { spawnSync } = require('child_process');
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const SITE = path.resolve(ROOT, '..', '..', 'frontend-react');

function buildSiteCss() {
  const cli = path.join(SITE, 'node_modules', 'tailwindcss', 'lib', 'cli.js');
  if (!fs.existsSync(cli)) {
    throw new Error('frontend-react has no node_modules: run `npm ci` in frontend-react first (the scene is styled by the site\'s Tailwind build).');
  }
  const cache = path.join(ROOT, '.cache');
  fs.mkdirSync(cache, { recursive: true });
  const config = path.join(cache, 'tailwind.config.ts');
  fs.writeFileSync(config,
    `import base from ${JSON.stringify(path.join(SITE, 'tailwind.config'))};\n`
    + `export default { ...base, content: [${JSON.stringify(path.join(ROOT, 'scenes', '*.html'))}] };\n`);
  const out = path.join(cache, 'site.css');
  const run = spawnSync(process.execPath, [cli, '-c', config, '-i', path.join(SITE, 'src', 'index.css'), '-o', out],
    { cwd: SITE, encoding: 'utf8' });
  if (run.status !== 0) throw new Error('tailwind failed:\n' + run.stderr);
  return out;
}

module.exports = { buildSiteCss };
