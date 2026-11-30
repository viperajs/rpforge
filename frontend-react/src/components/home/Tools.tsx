import { Link } from 'react-router';
import Icon, { type IconName } from '../Icon';
import { creditsText } from '../../lib/scriptforge';
import type { TierCosts } from '../../lib/catalog';

interface Tool {
  icon: IconName;
  name: string;
  to: string;
  body: string;
  /** The price line; `null` until the tier prices are known. */
  price: (tiers: TierCosts | null) => string | null;
  badge?: string;
  wide?: boolean;
}

const perTier = (tiers: TierCosts | null) => tiers && `${tiers.standard.label} ${creditsText(tiers.standard.credits)} · ${tiers.advanced.label} ${tiers.advanced.credits} · ${tiers.pro.label} ${tiers.pro.credits}`;

/** Every tool, with what it costs. The credit prices come from the server's
 * tiers (GET /models/tiers, or the build-time catalog in the prerender); the
 * rest are the fixed prices of backend/model_tiers.py, said in words. */
const TOOLS: Tool[] = [
  {
    icon: 'sparkles', name: 'Generate', to: '/scriptforge', wide: true,
    body: 'Describe a resource in plain words and get every file: manifest, client, server, config, NUI, SQL and a README.',
    price: (tiers) => (tiers ? `${perTier(tiers)}. The plan is free.` : 'The plan is free.'),
  },
  {
    icon: 'convert', name: 'Convert', to: '/scriptforge?mode=convert', wide: true,
    body: 'Port a script between QBCore, ESX and Qbox. Built to port, not rewrite: it is told to keep every check and message.',
    price: (tiers) => tiers && `A single file ${creditsText(tiers.standard.credits)} · a whole resource ${tiers.advanced.credits}, however many files.`,
  },
  {
    icon: 'wrench', name: 'Fix my script', to: '/scriptforge?mode=fix', wide: true,
    body: 'Attach the resource and paste the console error. You get what was wrong, the exact edits as a diff, and the fixed resource as a zip.',
    price: () => 'Priced by the size of the code. A fix that doesn\'t apply isn\'t charged.',
  },
  {
    icon: 'brush', name: 'Design mode', to: '/scriptforge',
    body: 'Open a generated UI full screen, click the part you want different and say what to change.',
    price: () => 'Paid per edit. Undo is free.',
  },
  {
    icon: 'image', name: 'Screenshot to script', to: '/scriptforge',
    body: 'Attach up to two screenshots of a UI you like. The layout is rebuilt as an original UI; logos and brand names are replaced.',
    price: () => 'No extra credits.',
  },
  {
    icon: 'shield', name: 'Script Checker', to: '/fivem-script-checker', badge: 'Free',
    body: 'Paste files or upload a zip. The manifest, the Lua syntax and backdoor patterns are checked in seconds, with no account and no AI.',
    price: () => 'Free.',
  },
  {
    icon: 'server', name: 'Deploy to Server', to: '/scriptforge',
    body: 'Pair your FiveM server once, then send a script to it from its result card. The last step is manual: move the folder and run ensure.',
    price: () => 'Free.',
  },
];

export default function Tools({ tiers }: { tiers: TierCosts | null }) {
  return (
    <ul className="tools grid gap-0 sm:gap-4 md:grid-cols-2 lg:grid-cols-12">
      {TOOLS.map((tool) => (
        <li key={tool.name} className={tool.wide ? 'lg:col-span-4' : 'lg:col-span-3'}>
          <Link to={tool.to} className="tool h-full">
            <span className="icon-tile"><Icon name={tool.icon} /></span>
            <span className="tool-go" aria-hidden="true"><Icon name="arrowRight" /></span>
            <h3>
              {tool.name}
              {tool.badge && <span className="badge badge-green">{tool.badge}</span>}
            </h3>
            <p>{tool.body}</p>
            <span className="tool-price">{tool.price(tiers) ?? ' '}</span>
          </Link>
        </li>
      ))}
    </ul>
  );
}
