import Icon from '../Icon';
import { GTA5, SIXM, type Mismatch, type Platform } from '../../lib/platform';

// Every word the site has about GTA VI is in this file: tools/check_claims.py
// refuses it anywhere else. Only an account the server names both games for
// sees it (lib/platform.ts gameShown). Say "for SixM" or "works with SixM";
// no logo, and no claim that anyone made or approved it
// (docs/handoff/gta6-sixm.md, section 4).

const NAMES: Record<Platform, string> = { [GTA5]: 'GTA V', [SIXM]: 'GTA VI' };
const GAMES: Platform[] = [GTA5, SIXM];

/** The game a chat builds for. A chat that has started keeps its game: the
 * switch then only says which. */
export default function GameSwitch({ value, locked, disabled = false, onPick }: {
  value: Platform;
  locked: boolean;
  disabled?: boolean;
  onPick: (game: Platform) => void;
}) {
  const other = value === SIXM ? GTA5 : SIXM;
  return (
    <div className="game-switch">
      <div className="mini-seg" role="group" aria-label="Game">
        {GAMES.map((game) => (
          <button
            key={game}
            type="button"
            aria-pressed={game === value}
            disabled={disabled || (locked && game !== value)}
            onClick={() => { if (!locked && !disabled && game !== value) onPick(game); }}
          >
            {NAMES[game]}
          </button>
        ))}
      </div>
      {locked && <span className="game-switch-note">This chat is for {NAMES[value]}. Start a new chat for {NAMES[other]}.</span>}
    </div>
  );
}

/** 409 platform_mismatch: the server's message, and the way to the game it
 * read. A chat that has started can't change its game, so there the button
 * takes the message to a new one. */
export function GameMismatch({ notice, current, locked, onSwitch }: {
  notice: Mismatch;
  current: Platform;
  locked: boolean;
  onSwitch: (game: Platform) => void;
}) {
  return (
    <div className="notice notice-warn" role="status">
      <Icon name="warning" />
      <div>
        <p>{notice.message}</p>
        {notice.found !== current && (
          <button type="button" className="btn-primary btn-sm mt-2" onClick={() => onSwitch(notice.found)}>
            {locked ? `Start a ${NAMES[notice.found]} chat` : `Switch to ${NAMES[notice.found]}`}
          </button>
        )}
      </div>
    </div>
  );
}

/** The top of an empty GTA VI chat. */
export function GameIntro() {
  return (
    <>
      <h1 className="chat-empty-title">Build a GTA VI script with AI</h1>
      <p className="chat-empty-body">
        Describe a resource for SixM and get every file, checked against the SixM API, with a README.
      </p>
    </>
  );
}
