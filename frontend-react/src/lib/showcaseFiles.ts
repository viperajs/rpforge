/** The two resources the home page shows under "Made with RP Forge", as their
 * downloads carry them (public/showcase/hud2.zip, luckybet.zip — the owner's
 * own zips, 2026-11-11, with macOS's .DS_Store files left out). The page lists
 * each one's code files with their line counts and offers the zip;
 * tests/showcaseFiles.test.mjs opens both zips and holds this list to them.
 * Pure data, so node can load it as it is. */
export interface ShowcaseFile { name: string; lines: number }
export interface ShowcaseResource {
  /** The folder inside the zip: the resource's name on a server. */
  folder: string;
  zip: string;
  files: ShowcaseFile[];
  /** What else the zip holds beside the listed files, in words ('' for nothing). */
  extra: string;
}

export const SHOWCASE_FILES: Record<'hud' | 'luckybet', ShowcaseResource> = {
  hud: {
    folder: 'hud2',
    zip: '/showcase/hud2.zip',
    files: [
      { name: 'fxmanifest.lua', lines: 39 },
      { name: 'client.lua', lines: 1023 },
      { name: 'config.lua', lines: 170 },
      { name: 'server.lua', lines: 29 },
      { name: 'html/index.html', lines: 295 },
      { name: 'html/script.js', lines: 1816 },
      { name: 'html/style.css', lines: 578 },
      { name: 'README.md', lines: 197 },
    ],
    extra: '8 font files and their licence',
  },
  luckybet: {
    folder: 'luckybet',
    zip: '/showcase/luckybet.zip',
    files: [
      { name: 'fxmanifest.lua', lines: 32 },
      { name: 'config.lua', lines: 64 },
      { name: 'client/main.lua', lines: 133 },
      { name: 'server/main.lua', lines: 872 },
      { name: 'sql/install.sql', lines: 19 },
      { name: 'html/index.html', lines: 298 },
      { name: 'html/script.js', lines: 2048 },
      { name: 'html/style.css', lines: 436 },
      { name: 'README.md', lines: 88 },
    ],
    extra: '',
  },
};

export const totalLines = (r: ShowcaseResource): number => r.files.reduce((n, f) => n + f.lines, 0);
