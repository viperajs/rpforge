/** The verification report the backend stores with every ScriptForge build or
 * conversion (backend/verify_pipeline.py: finalize). Older generations have
 * none — every consumer must treat it as optional. */

export type Severity = 'critical' | 'high' | 'medium' | 'low';

export const SEVERITIES: Severity[] = ['critical', 'high', 'medium', 'low'];

export interface VerificationFinding {
  rule: string;
  severity: Severity;
  stage: string;
  file: string | null;
  line: number | null;
  message: string;
  fix: string;
  source: string;
  /** Lua that does not compile — the one finding that stops delivery. */
  blocking?: boolean;
}

export interface VerificationStage {
  id: 'validation' | 'lint' | 'security' | 'nui' | 'manifest' | 'boot' | string;
  label: string;
  status: 'passed' | 'failed' | 'warn' | 'skipped' | string;
  note?: string;
  tools?: string[];
  seconds?: number;
}

export interface VerificationReport {
  version: number;
  stages: VerificationStage[];
  counts: Record<Severity, number>;
  findings: VerificationFinding[];
  findings_total: number;
  retried: boolean;
  first_attempt?: { counts: Record<Severity, number>; blocking: number };
}

/** Worst severity with at least one finding, or null when clean. */
export function worstSeverity(report: VerificationReport): Severity | null {
  return SEVERITIES.find((s) => (report.counts?.[s] || 0) > 0) ?? null;
}
