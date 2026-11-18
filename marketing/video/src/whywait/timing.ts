/**
 * The "Why wait?" ad's clock and copy. Times come from cues.json (shared with
 * the soundtrack); the copy has two variants, because the hook's first line
 * goes stale the day the game launches:
 *
 *   coming  "GTA 6 IS COMING." / "PC PLAYERS WILL HAVE TO WAIT."   (before launch)
 *   here    "GTA 6 IS HERE."   / "PC PLAYERS STILL HAVE TO WAIT."  (from launch day)
 */
import cues from './cues.json';

export const FPS = 30;
export const DURATION = cues.duration;
export const BEAT = 60 / cues.bpm;
export const CUT = { ...cues.cut, end: cues.duration };
export const CUE = cues.cue;

export type Variant = 'coming' | 'here';
export const COPY: Record<Variant, { hook: string; wait: [string, string, string] }> = {
  coming: { hook: 'IS COMING.', wait: ['PC PLAYERS', 'WILL HAVE', 'TO WAIT.'] },
  here: { hook: 'IS HERE.', wait: ['PC PLAYERS', 'STILL HAVE', 'TO WAIT.'] },
};

/** What the product beat types, files it lists and checks it ticks. */
export const PROMPT = 'bank heist with a hacking minigame';
export const FILES = ['fxmanifest.lua', 'config.lua', 'client.lua', 'server.lua', 'html/index.html', 'html/app.js', 'README.md'];
export const CHECKS = ['Lua compiles', 'Security checks', 'UI wiring'];
export const MORE_PROMPTS = ['police MDT for QBCore', 'drug lab with deliveries', 'street race phone app', 'custom HUD for ESX'];
export const FEATURES = ['HEISTS', 'POLICE', 'JOBS', 'GANGS', 'ECONOMY', 'RACING'];
