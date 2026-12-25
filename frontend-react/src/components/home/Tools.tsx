import { Link } from 'react-router';
import Icon from '../Icon';
import { creditsText } from '../../lib/scriptforge';
import { resourceCredits, type TierCosts } from '../../lib/catalog';
import { toolPrices, type V2Action } from '../../lib/creditsV2';

interface Tool {
  name: string;
  to: string;
  body: string;
  /** The price line; `null` until the tier prices are known. */
  price: (tiers: TierCosts | null) => string | null;
  /** Under credits v2 the line comes from the server's action table instead
   *  (lib/creditsV2.ts toolPrices): this tool's key in it. */
  v2?: keyof ReturnType<typeof toolPrices>;
  /** Its block (index.css); light grey unless said. */
  band?: string;
  /** Its place in the grid: the main tile, or two columns wide. */
  size?: 'is-main' | 'is-wide';
}

/** Every tool as a tile, with what it costs. The credit prices come from the server's
 * tiers (GET /models/tiers, or the build-time catalog in the prerender); the
 * rest are the fixed prices of backend/model_tiers.py, said in words. */
const TOOLS: Tool[] = [
  {
    name: 'Generate', to: '/scriptforge', band: 'band-hot', size: 'is-main',
    body: 'Describe a resource in plain words and get every file: manifest, client, server, config, NUI, SQL and a README.',
    price: () => 'Credits a script. The plan is free.',
  },
  {
    name: 'Convert', to: '/scriptforge?mode=convert',
    body: 'Port a script between QBCore, ESX and Qbox. Built to port, not rewrite: it is told to keep every check and message.',
    // The tier's price is the least a conversion costs: a large one is priced by its size (lib/quote.ts).
    price: (tiers) => tiers && `A single file from ${creditsText(tiers.standard.credits)} · a whole resource from ${resourceCredits(tiers)}. A large one is priced by its size, shown before it runs.`,
    v2: 'convert',
  },
  {
    name: 'Fix my script', to: '/scriptforge?mode=fix',
    body: 'Attach the resource and paste the console error. You get what was wrong, the exact edits as a diff, and the fixed resource as a zip.',
    price: () => 'Priced by the size of the code. A fix that doesn\'t apply isn\'t charged.',
    v2: 'fix',
  },
  {
    name: 'Design mode', to: '/scriptforge',
    body: 'Open a generated UI full screen, click the part you want different and say what to change.',
    price: () => 'Paid per edit. Undo is free.',
    v2: 'design',
  },
  {
    name: 'Screenshot to script', to: '/scriptforge',
    body: 'Attach up to two screenshots of a UI you like. The layout is rebuilt as an original UI; logos and brand names are replaced.',
    price: () => 'No extra credits.',
    v2: 'screenshot',
  },
  {
    name: 'Script Checker', to: '/fivem-script-checker', band: 'band-night', size: 'is-wide',
    body: 'Paste files or upload a zip. The manifest, the Lua syntax and backdoor patterns are checked in seconds, with no account and no AI.',
    price: () => 'Free.',
  },
  {
    name: 'Deploy to Server', to: '/scriptforge', size: 'is-wide',
    body: 'Pair your FiveM server once, then send a script to it from its result card. The last step is manual: move the folder and run ensure.',
    price: () => 'Free.',
  },
];

/** `actions` is the credits v2 catalog's table, only once the server is on it. */
export default function Tools({ tiers, actions }: { tiers: TierCosts | null; actions?: V2Action[] | null }) {
  const v2 = actions ? toolPrices(actions) : null;
  return (
    <ul className="tools">
      {TOOLS.map((tool) => (
        <li key={tool.name} className={tool.size}>
          <Link to={tool.to} className={`tool ${tool.band ?? 'band-quiet'}`}>
            <h3>
              {tool.name}
              <span className="tool-go" aria-hidden="true"><Icon name="arrowRight" /></span>
            </h3>
            <p>{tool.body}</p>
            {tool.size === 'is-main' && tiers && (
              <dl className="tool-tiers">
                {[tiers.standard, tiers.plus, tiers.pro].map((t) => (
                  <div key={t.label}><dt>{t.label}</dt><dd>{t.credits}</dd></div>
                ))}
              </dl>
            )}
            <span className={tool.size === 'is-main' ? 'font-bold' : 'tool-price'}>{(tool.v2 && v2?.[tool.v2]) || tool.price(tiers) || ' '}</span>
          </Link>
        </li>
      ))}
    </ul>
  );
}
