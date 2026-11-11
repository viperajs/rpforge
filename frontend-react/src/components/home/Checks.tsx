import Icon from '../Icon';
import { CodeLines } from './code';
import { COFFEE_SHOP as DEMO } from '../../lib/demos/coffeeShop';
import { findingSummary, fixedLines, flaggedLines } from '../../lib/homeReplay';
import { useT } from '../../lib/i18n';

/** What each stage of backend/verify_pipeline.py does, in the order it runs.
 * The stage names are the product's own (i18n verify.stage.*). */
const DOES: Record<string, string> = {
  validation: 'Known FiveM failure patterns: a wrong game line, files the manifest declares but the output lacks, money or items handed over after a removal nobody checked.',
  lint: 'Every .lua file is compiled with the real Lua 5.4 compiler, FiveM\'s own syntax included, and the NUI JavaScript is parsed. Compiled, never run.',
  security: 'Server handlers a client can reach are read for exploit patterns: a price the client chose, a reward with no distance check, SQL built from strings, an item count below zero.',
  nui: 'Every message the Lua sends has a handler in the page, every callback the page posts is registered, and the cursor is released when the UI closes.',
  manifest: 'fxmanifest.lua lists files that exist, and the code calls exports the framework really has and declares what it depends on.',
};

/** The checks every build goes through, beside what they caught in the build
 * the page replays: the validator's finding on its first draft and the same
 * passage before and after the one correction (lib/demos/coffeeShop.ts). */
export default function Checks() {
  const t = useT();
  const { before, after, file } = DEMO.firstDraft;

  return (
    <div className="grid gap-10 lg:grid-cols-[minmax(0,0.92fr)_minmax(0,1.08fr)] lg:gap-14">
      <ol>
        {DEMO.checks.stages.map((stage, i) => (
          <li key={stage.id} className="check-row">
            <span>0{i + 1}</span>
            <h3>{t(`verify.stage.${stage.id}`)}</h3>
            <p>{DOES[stage.id]}</p>
          </li>
        ))}
      </ol>

      <figure className="frame self-start">
        <div className="frame-bar">
          <Icon name="shield" />
          <span className="truncate"><b>{file}</b> in the build replayed above</span>
        </div>
        <p className="flex items-start gap-3 px-4 py-4 text-sm leading-relaxed text-[#fecaca]">
          <Icon name="warning" className="mt-1 text-[#fca5a5]" />
          <span>{findingSummary(DEMO.firstDraft.finding)}</span>
        </p>
        <div className="catch-label" data-kind="before">First draft</div>
        <pre className="catch-code">
          <CodeLines lines={before.lines} language="lua" from={before.from} marks={flaggedLines(DEMO)} markClass="is-flagged" dedent />
        </pre>
        <div className="catch-label" data-kind="after">Delivered, after one correction</div>
        <pre className="catch-code">
          <CodeLines lines={after.lines} language="lua" from={after.from} marks={fixedLines(DEMO)} markClass="is-fixed" dedent />
        </pre>
        <figcaption className="border-t border-line px-4 py-4 text-sm leading-relaxed text-muted">
          The first draft was sent back once with that finding. The delivered file records whether the removal went
          through and stops when it did not, and it passed all five stages.
        </figcaption>
      </figure>
    </div>
  );
}
