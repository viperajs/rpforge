// Bundles the extension and @rpforge/checker-client (read from its TypeScript
// source through tsconfig.json's paths) into one CommonJS file: VS Code 1.90
// loads only CommonJS extension entry points.
import * as esbuild from 'esbuild';

const production = process.argv.includes('--production');

await esbuild.build({
  entryPoints: ['src/extension.ts'],
  bundle: true,
  outfile: 'dist/extension.js',
  platform: 'node',
  format: 'cjs',
  target: 'node18',
  external: ['vscode'],
  tsconfig: 'tsconfig.json',
  sourcemap: !production,
  minify: production,
  legalComments: 'none',
  logLevel: 'info',
  // import.meta is empty in a CommonJS bundle; fail instead of shipping a
  // client that silently reads undefined.
  logOverride: { 'empty-import-meta': 'error' },
});
