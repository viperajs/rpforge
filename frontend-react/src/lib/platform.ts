// Which game a chat builds for (backend platforms.py). GTA V is the default and, for an account GET /models/tiers names
// no games for, the only one: such an account sees no switch and sends no new
// field. The words a page shows about the other game live in one file,
// components/chat/GameSwitch.tsx — tools/check_claims.py refuses them
// everywhere else, here too. Pure: node's test runner covers it
// (tests/gameSwitch.test.mjs).
import type { ModelTiers } from '../types';
import type { ComposerMode } from './composer';

export const GTA5 = 'gta5-fivem';
export const SIXM = 'gta6-sixm';
export type Platform = typeof GTA5 | typeof SIXM;

/** What the server writes where a FiveM chat or resource names its framework
 * (backend sixm_build.FRAMEWORK). */
export const SIXM_FRAMEWORK = 'SixM';

export const isSixm = (framework: string | null | undefined): boolean => framework === SIXM_FRAMEWORK;

/** GET /models/tiers: the tiers, and the games this account can pick from —
 * none unless the server names both. */
export function readTiers(payload: Record<string, unknown>): { tiers: ModelTiers; games: Platform[] } {
  const { platforms, ...tiers } = payload;
  const named = Array.isArray(platforms) ? [GTA5, SIXM].filter((key) => platforms.includes(key)) : [];
  return { tiers: tiers as ModelTiers, games: named.length > 1 ? named as Platform[] : [] };
}

/** The game of a saved chat: the server names it only when it isn't GTA V. */
export const chatPlatform = (platform: unknown): Platform => (platform === SIXM ? SIXM : GTA5);

/** Whether the switch is on screen: the account can pick, or the open chat is
 * the other game's (from before the account lost it). */
export const gameShown = (games: Platform[], current: Platform): boolean => games.length > 1 || current === SIXM;

/** A chat keeps the game of its first message (backend _turn_platform). A
 * message only the browser has — a refused first turn — binds nothing. */
export const gameLocked = (chatId: number | null, messages: { id: number }[]): boolean =>
  chatId !== null && messages.some((m) => m.id > 0);

/** Convert and Fix are for FiveM resources. */
export const modeFor = (platform: Platform, mode: ComposerMode): ComposerMode => (platform === SIXM ? 'build' : mode);

/** What a turn says about its target: its framework, as ever — or, for the
 * other game, the platform and no framework. */
export const turnTarget = (platform: Platform, framework: string): { framework: string } | { platform: Platform } =>
  (platform === SIXM ? { platform } : { framework });

/** The server read another game in the request than the one picked. */
export interface Mismatch { message: string; found: Platform }

export function mismatchFrom(status: number, detail: any): Mismatch | null {
  if (status !== 409 || detail?.error !== 'platform_mismatch' || typeof detail.message !== 'string') return null;
  return detail.found === GTA5 || detail.found === SIXM ? { message: detail.message, found: detail.found } : null;
}
