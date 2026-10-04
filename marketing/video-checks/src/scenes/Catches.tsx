import {useCurrentFrame} from 'remotion';
import {ramp, rise, whip} from '../fx';
import {Shell} from '../Stage';
import {C, F, gradientText, type Sev} from '../theme';
import {at, EV} from '../time';
import {Kicker, SevChip} from '../ui/bits';
import type {SceneProps} from './types';

// One line per rule in docs/security_rules.md, with that rule's severity.
const ITEMS: Array<[Sev, string]> = [
  ['critical', 'Client-chosen prices & amounts'],          // client-trusted-value
  ['high', 'Payouts with no distance check'],              // reward-no-distance-or-cooldown
  ['critical', 'Events on a player the client picks'],     // net-event-client-chosen-player
  ['critical', 'SQL built from client input'],             // sql-string-concat
  ['critical', 'Client data in ExecuteCommand or load()'], // exec-command-injection, dynamic-code-load
  ['high', 'Commands anyone can run'],                     // command-no-permission
  ['high', 'Discord webhooks leaked to the client'],       // webhook-exposed-to-client
];

/** A row's background flash: full on the stamp, gone ~10 frames later. */
const flashAt = (f: number, t: number) => (f < t ? 0 : Math.exp(-(f - t) / 4));

// Beats 16-23: the rule count, then one rule per beat.
export const Catches: React.FC<SceneProps> = (p) => {
  const f = useCurrentFrame();
  const n = Math.round(18 * ramp(f, 0, 10));
  const glow = 0.35 + 0.65 * Math.exp(-Math.max(0, f - 10) / 12);
  return (
    <Shell {...p}>
      <Kicker style={rise(f, 0)}>02 · Security scan</Kicker>
      <div style={{...rise(f, 1), display: 'flex', alignItems: 'center', gap: 26, marginTop: 10}}>
        <span style={{...gradientText, fontFamily: F.display, fontWeight: 800, fontSize: 132, lineHeight: 1, minWidth: 150, textAlign: 'right',
          filter: `drop-shadow(0 0 ${28 * glow}px rgba(249,115,22,${0.8 * glow}))`}}>{n}</span>
        <div>
          <div style={{fontFamily: F.display, fontWeight: 700, fontSize: 52, lineHeight: 1.05, color: C.text}}>security rules</div>
          <div style={{fontFamily: F.sans, fontSize: 26, lineHeight: 1.35, color: C.muted, marginTop: 6}}>
            from FiveM docs, framework docs<br />and known exploits
          </div>
        </div>
      </div>
      <div style={{display: 'flex', flexDirection: 'column', gap: 12, marginTop: 30}}>
        {ITEMS.map(([sev, label], i) => (
          <div key={label} style={{...whip(f, at('catches', EV.catches[i]), 120), display: 'flex', alignItems: 'center', gap: 22,
            position: 'relative', margin: '0 -14px', padding: '2px 14px', borderRadius: 14,
            background: `rgba(${sev === 'critical' ? '239,68,68' : '249,115,22'},${0.28 * flashAt(f, at('catches', EV.catches[i]))})`}}>
            <div style={{width: 146, flexShrink: 0}}><SevChip tone={sev}>{sev}</SevChip></div>
            <span style={{fontFamily: F.sans, fontWeight: 500, fontSize: 34, color: C.text, whiteSpace: 'nowrap'}}>{label}</span>
          </div>
        ))}
      </div>
      <div style={{...rise(f, at('catches', EV.catchesMore), 8, 12), marginTop: 22, fontFamily: F.sans, fontSize: 26, color: C.muted}}>
        + NUI HTML injection, sandbox violations, wrong framework APIs…
      </div>
    </Shell>
  );
};
