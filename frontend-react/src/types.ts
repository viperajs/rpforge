import type { VerificationReport } from './lib/verification';
import type {
  Blocker, GenerationFeedback, PurchaseStatus, RanOnServer, Rating, SurveyStatus,
} from './lib/feedback';

export interface LoreOutput {
  title: string;
  tags?: string[];
  word_count?: number;
  sections?: { heading: string; content: string }[];
}

export interface ScriptOutput {
  title: string;
  framework: string;
  files: { name: string; language: string; content: string }[];
  truncated?: boolean;
  validated?: boolean;
  validation_errors?: string[];
  verification?: VerificationReport;   // automated checks; absent on older generations
  model?: string;   // Anthropic model id that produced this resource
}

/** ScriptForge model tier (from GET /models/tiers). */
export interface ModelTier {
  credits: number;
  label: string;
  /** The tier the site recommends (backend model_tiers.RECOMMENDED_TIER). */
  recommended?: boolean;
  /** What this account's free first build costs on this tier, while it has
   * that offer (GET /chat/plan-status `first_pro_credits`, lib/guided.ts). */
  first_build_credits?: number;
  /** On the converter's two tiers, before credits v2: the least a conversion
   * costs — a whole resource's is more than its tier's build. */
  convert_credits?: number;
  trial?: boolean;   // tester-trial credits can pay for this tier (Standard only)
  /** Fix my script's price on this tier by code size, smallest first; null =
   * no fix on this tier (backend model_tiers.FIX_TIERS). */
  fix?: { max_bytes: number; credits: number }[] | null;
  /** Credits v2 only (backend credits_v2.tier_prices): a build sent with
   * screenshots, and what a conversion on this tier is quoted by its size —
   * null for a tier the converter never picks. Absent before the switch. */
  screenshot_credits?: number;
  convert?: { max_chars: number; credits: number }[] | null;
  /** Before credits v2, on the converter's two tiers (2026-12-06): a
   * conversion costs `credits` up to `included` lines of Lua and JavaScript
   * and `step_credits` more for every further `step` lines or part of them. */
  convert_lines?: { included: number; step: number; step_credits: number } | null;
  /** Until credits v2 (2026-12-07): a conversion, a fix and a build sent with
   * screenshots are priced by their size — `credits` and `fix` are then the
   * least they cost, and the price comes from POST /chat/quote (lib/quote.ts). */
  size_quote?: boolean;
}
export type ModelTiers = Record<string, ModelTier>;

export interface ConvertOutput {
  title?: string;
  from_framework: string;
  to_framework: string;
  files: { name: string; language: string; content: string }[];
  truncated?: boolean;
  validated?: boolean;
  validation_errors?: string[];
  verification?: VerificationReport;   // automated checks; absent on older generations
  model?: string;   // Anthropic model id that produced this conversion
}

export interface Generation<T = any> {
  id: number;
  type: 'lore' | 'mission' | 'npc' | 'business' | 'script' | 'convert' | string;
  input_params: Record<string, any>;
  output: T | null;
  model?: string | null;   // Anthropic model id (script/convert); null for local-model gens
  tier?: string | null;    // a tier key, a retired one's included ("advanced"); null for none
  created_at: string;
  resource_name?: string;  // outputs with files: the zip/README/Deploy folder name
  feedback?: GenerationFeedback | null;  // the user's own rating; null = not rated
}

export interface AdminUser {
  id: number;
  email: string;
  credits: number;
  trial_credits: number;             // active trial bucket; 0 once expired
  trial_expires_at: string | null;   // null when no active trial
  trial_granted_at: string | null;   // set once a trial was ever granted (one per user)
  generations_used: number;
  is_admin: boolean;
  created_at: string | null;
  // Anti-farming (2026-11-16): verified or not, the signup credit, a
  // payment, the signup flag and an admin's ban (backend main.admin_list_users).
  email_verified: boolean;
  bonus: 'granted' | 'revoked' | 'withheld' | 'none';
  bonus_withheld_reason: string | null;
  paid: boolean;
  signup_flagged_at: string | null;
  signup_flag_reason: string | null;
  banned_at: string | null;
  ban_reason: string | null;
}

/** One account in Admin → Users → Review (backend main.admin_linked_accounts). */
export interface AdminAccount {
  id: number;
  email: string;
  created_at: string | null;
  credits: number;
  credits_used: number;
  bonus: AdminUser['bonus'];
  bonus_withheld_reason: string | null;
  paid: boolean;
  email_verified: boolean;
  is_admin: boolean;
  flagged: string | null;
  banned_at: string | null;
  ban_reason: string | null;
}

export interface AdminLinkedAccounts {
  user: AdminAccount & {
    signup_ip: string | null;
    verify_ip: string | null;
    signup_device: string | null;
    last_device: string | null;
    last_device_at: string | null;
  };
  linked: (AdminAccount & { reasons: ('email' | 'network' | 'device')[] })[];
  truncated: boolean;
}

/** One admin credit adjustment (backend main._credit_adjustment). `delta` is
 * what the balance moved by — less than asked when the floor at 0 cut a
 * removal, and then `reason` starts with what was asked. */
export interface AdminCreditAdjustment {
  id: number;
  delta: number;
  reason: string | null;
  admin_id: number;
  admin_email: string | null;   // null once that admin's account is gone
  created_at: string | null;
}

/** GET /admin/users/{id}/credit-adjustments: the newest 20. */
export interface AdminCreditAdjustments {
  user_id: number;
  credits: number;
  adjustments: AdminCreditAdjustment[];
}

/** POST /admin/users/{id}/adjust-credits. */
export interface AdminCreditAdjustResult {
  ok: true;
  user_id: number;
  delta: number;       // applied
  requested: number;   // asked
  credits: number;     // the balance after it
  adjustment: AdminCreditAdjustment;
}

export interface EngagementPeriod {
  key: string;
  label: string;
  visits: number;
  signed_in_visits: number;
  unique_signed_in_users: number;
  total_seconds: number;
  avg_seconds: number;
  median_seconds: number;
  avg_seconds_signed_in: number;
  avg_seconds_visitors: number;
}

export interface PageStat {
  path: string;
  views: number;
  visits: number;
  total_seconds: number;
  avg_seconds: number;
  exits: number;
  exit_rate: number;
}

export interface AdminEngagement {
  online_now: number;
  heartbeat_interval: number;
  periods: EngagementPeriod[];
  pages: PageStat[];
  /** Forge, the helper in the corner, over the last 30 days (admin_metrics.buddy_summary). */
  buddy?: BuddyStats;
}

export interface BuddyStats {
  visits: number;
  opened_visits: number;
  opened_share: number;
  users: number;
  opened_users: number;
  opened_user_share: number;
  tips_viewed: number;
  hidden: number;
  shown_again: number;
}

export interface VisitStep {
  kind: 'page' | 'action' | 'error';
  label: string;
  seconds: number;
  at: string;
}

export interface AdminVisit {
  id: string;
  user_email: string | null;
  started_at: string;
  last_seen_at: string;
  active_seconds: number;
  online: boolean;
  page_count: number;
  steps: VisitStep[];
  steps_truncated: number;
  exit_page: string | null;
  exit_page_seconds: number | null;
  last_event: { kind: 'action' | 'error'; label: string } | null;
  left_after_error: boolean;
}

export interface CreditPack {
  credits: number;
  amount_cents: number;
  label: string;
}

/** One script rating, from GET /admin/feedback. */
export interface AdminRating {
  id: number;
  generation_id: number;
  user_id: number;
  user_email: string | null;   // null only if the user is gone
  type: string | null;         // null only if the generation is gone
  title: string | null;
  tier: string | null;    // null when the model maps to no tier
  model: string | null;
  rating: Rating;
  ran_on_server: RanOnServer | null;
  comment: string | null;
  created_at: string;
  updated_at: string;
}

export interface AdminRatingsSummary {
  total: number;
  up: number;
  down: number;
  ran_yes: number;
  ran_no: number;
  ran_not_tried: number;
  by_tier: Record<string, { up: number; down: number }>;   // tier key, or "other"
}

/** GET /admin/feedback: the summary covers every rating, `items` is one page,
 * most recently changed first. */
export interface AdminRatings {
  summary: AdminRatingsSummary;
  items: AdminRating[];
}

/** A user the product survey can still be sent to. */
export interface SurveyEligibleUser {
  user_id: number;
  email: string;
  generations: number;              // successful, plans not counted
  last_generation_at: string | null;
  purchased: boolean;               // any paid purchase
  trial_granted_at: string | null;
  created_at: string | null;
}

export interface AdminSurveyRow {
  user_id: number;
  email: string;
  sent_at: string;
  answered_at: string | null;
  status: SurveyStatus;
  usefulness: number | null;        // 1–5
  purchase_status: PurchaseStatus | null;
  blocker: Blocker | null;
  improve: string | null;
}

/** GET /admin/survey. `surveys` is newest sent first. */
export interface AdminSurvey {
  eligible: SurveyEligibleUser[];
  surveys: AdminSurveyRow[];
}

/** POST /admin/survey/send. A failed email leaves that user eligible. */
export interface SurveySendResult {
  sent: number[];
  skipped: { user_id: number; reason: string }[];
  failed: number[];
}
