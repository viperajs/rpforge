import { useState } from 'react';
import Icon from '../Icon';
import { useT } from '../../lib/i18n';
import { SEVERITIES, worstSeverity, type VerificationReport } from '../../lib/verification';

/** Per-severity summary of a generation's automated checks (lint, security
 * rules, manifest/framework, FXServer boot), expandable to stages and
 * findings. Shown inside FilesCard in the chat and the Dashboard history. */
export default function VerificationPanel({ report }: { report: VerificationReport }) {
  const t = useT();
  const [open, setOpen] = useState(false);
  const worst = worstSeverity(report);
  const counts = report.counts || ({} as VerificationReport['counts']);
  const shown = report.findings || [];
  const hidden = Math.max(0, (report.findings_total || shown.length) - shown.length);

  return (
    <div className={`chat-verify ${worst ? `is-${worst}` : 'is-clean'}`}>
      <button
        type="button"
        className="chat-verify-head"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
      >
        <span className="chat-verify-title">
          <Icon name={worst === 'critical' || worst === 'high' ? 'warning' : 'shield'} />
          {t('verify.title')}
        </span>
        <span className="chat-verify-chips">
          {worst === null ? (
            <span className="sev-chip sev-clean">{t('verify.clean')}</span>
          ) : (
            SEVERITIES.filter((s) => (counts[s] || 0) > 0).map((s) => (
              <span key={s} className={`sev-chip sev-${s}`}>
                {t('verify.chip').replace('{n}', String(counts[s])).replace('{sev}', t(`verify.sev.${s}`))}
              </span>
            ))
          )}
          <span className="chat-verify-toggle">{open ? t('verify.hide') : t('verify.details')}</span>
        </span>
      </button>

      {open && (
        <div className="chat-verify-body">
          <ul className="chat-verify-stages">
            {report.stages.map((stage) => (
              <li key={stage.id}>
                <span className={`stage-pill stage-${stage.status}`}>{t(`verify.status.${stage.status}`, stage.status)}</span>
                <span className="chat-verify-stage-label">{t(`verify.stage.${stage.id}`, stage.label)}</span>
                {(stage.tools?.length || stage.note) && (
                  <span className="chat-verify-note">
                    {[stage.tools?.join(', '), stage.note].filter(Boolean).join(' — ')}
                  </span>
                )}
              </li>
            ))}
          </ul>

          {shown.length > 0 && (
            <ul className="chat-verify-findings">
              {shown.map((f, i) => (
                <li key={`${f.rule}-${f.file}-${f.line}-${i}`}>
                  <div className="chat-verify-finding-head">
                    <span className={`sev-chip sev-${f.severity}`}>{t(`verify.sev.${f.severity}`)}</span>
                    <code>{f.rule}</code>
                    {f.file && (
                      <span className="chat-verify-where">
                        {f.file}{f.line ? `:${f.line}` : ''}
                      </span>
                    )}
                  </div>
                  <p>{f.message}</p>
                  <p className="chat-verify-fix">
                    <strong>{t('verify.fix')}</strong> {f.fix}{' '}
                    {f.source && (
                      <a href={f.source} target="_blank" rel="noopener noreferrer">{t('verify.source')}</a>
                    )}
                  </p>
                </li>
              ))}
            </ul>
          )}
          {hidden > 0 && <p className="chat-verify-note">{t('verify.more').replace('{n}', String(hidden))}</p>}
          {report.retried && <p className="chat-verify-note">{t('verify.retried')}</p>}
          <p className="chat-verify-note">{t('verify.disclaimer')}</p>
        </div>
      )}
    </div>
  );
}
