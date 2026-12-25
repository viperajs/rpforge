/** Made with RP Forge: in-game screenshots of a HUD and the screens of a phone
 * app, both the owner's own resources (public/showcase/, cut from the two
 * sheets the owner supplied on 2026-11-11). Pictures only: the page says what
 * they are and nothing about how they were prompted or what they cost. */

import Icon from '../Icon';
import { SHOWCASE_FILES, totalLines, type ShowcaseResource } from '../../lib/showcaseFiles';

/** `half`: on a phone, where the wall is two columns, this shot takes one
 * (the squarer ones); the wide ones take the row. */
interface Shot { src: string; label: string; alt: string; width: number; height: number; half?: boolean }

const shot = (file: string, label: string, alt: string, width: number, height: number, half = false): Shot =>
  ({ src: `/showcase/${file}.webp`, label, alt, width, height, half });

// Three columns of the wall, each a stack.
const HUD: Shot[][] = [
  [
    shot('hud-speedometer', 'Speedometer', 'In game: a round speedometer at 85 km/h in third gear, with fuel at 64% and engine health at 92%', 780, 380),
    shot('hud-compass', 'Compass', 'In game: a compass strip heading 79° east, with the street and district under it', 780, 192),
    shot('hud-status-hexagon', 'Status · hexagons', 'In game: seven hexagon status gauges, each with its value under it', 776, 150),
  ],
  [
    shot('hud-player-card', 'Player card', 'In game: a player card with the server name, the player ID, the job, cash and bank balance', 540, 307),
    shot('hud-status-bars', 'Status · bars', 'In game: the same statuses as segmented bars with their values', 330, 288, true),
  ],
  [
    shot('hud-notifications', 'Notifications', 'In game: four notifications — a dispatch call, a low fuel warning, a shop error and a seatbelt confirmation', 550, 508, true),
  ],
];

function Tile({ s }: { s: Shot }) {
  return (
    <figure className={s.half ? 'tile tile-half' : 'tile'}>
      <div className="tile-shot">
        <img src={s.src} alt={s.alt} width={s.width} height={s.height} loading="lazy" decoding="async" />
      </div>
      <figcaption className="tile-label">{s.label}</figcaption>
    </figure>
  );
}

/** A shown resource's files, as its zip carries them, and the zip itself. */
function ResourceFiles({ res, label }: { res: ShowcaseResource; label: string }) {
  return (
    <div className="resource-files">
      <div className="resource-files-head">
        <span className="text-sm text-subtle">
          <span className="mono text-xs">resources/{res.folder}</span> · {res.files.length} files · {totalLines(res).toLocaleString('en-US')} lines
          {res.extra ? ` · plus ${res.extra}` : ''}
        </span>
        <a href={res.zip} download className="btn-outline btn-sm" aria-label={`Download ${label} as a zip`}>
          <Icon name="download" /> Download .zip
        </a>
      </div>
      <ul>
        {res.files.map((f) => (
          <li key={f.name}>
            <Icon name="code" />
            <span className="truncate">{f.name}</span>
            <small>{f.lines.toLocaleString('en-US')}<span className="file-unit"> lines</span></small>
          </li>
        ))}
      </ul>
    </div>
  );
}

export default function Showcase() {
  return (
    <div className="flex flex-col gap-14">
      <div>
        <div className="mb-5 flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
          <h3 className="text-2xl font-bold leading-tight">A HUD for an ESX server</h3>
          <p className="text-subtle">In-game screenshots</p>
        </div>
        <div className="wall">
          {HUD.map((column, i) => (
            <div key={i} className="wall-col">
              {column.map((s) => <Tile key={s.src} s={s} />)}
            </div>
          ))}
        </div>
        <ResourceFiles res={SHOWCASE_FILES.hud} label="the HUD" />
      </div>

      <div>
        <div className="mb-5 flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
          <h3 className="text-2xl font-bold leading-tight">LuckyBet, an in-game phone app for QBCore</h3>
          <p className="text-subtle">In-game currency only</p>
        </div>
        <figure className="frame">
          <img
            src="/showcase/luckybet.webp"
            alt="Five phone screens of the LuckyBet app: blackjack, dice, the lobby with eight games, mines and roulette"
            width={1600}
            height={900}
            loading="lazy"
            decoding="async"
            className="block h-auto w-full"
          />
        </figure>
        <ResourceFiles res={SHOWCASE_FILES.luckybet} label="LuckyBet" />
      </div>
    </div>
  );
}
