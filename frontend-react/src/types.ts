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
  model: string;
  trial?: boolean;   // tester-trial credits can pay for this tier (Standard only)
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
  tier?: string | null;    // "standard" | "advanced" | "pro" | null
  created_at: string;
  resource_name?: string;  // outputs with files: the zip/README/Deploy folder name
  feedback?: GenerationFeedback | null;  // the user's own rating; null = not rated
}

export interface AdminStats {
  total_users: number;
  total_generations: number;
  today_generations: number;
  failed_generations: number;
  credits_outstanding: number;
  type_breakdown: Record<string, number>;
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
}

export interface AdminGeneration extends Generation {
  user_id: number;
  user_email: string;
  credits_charged?: number;
}

export interface AdminTierCost {
  tier: string;
  model: string;
  label: string;
  generations: number;
  successes: number;
  failures: number;
  credits_charged: number;
  input_tokens: number;
  output_tokens: number;
  cache_read_input_tokens: number;
  cache_creation_input_tokens: number;
  usd_cost: number;
  usd_cost_per_generation: number;
  revenue_eur: number;
  gross_margin_eur: number;
}

export interface AdminCosts {
  price_per_credit_eur: number;
  note: string;
  tiers: AdminTierCost[];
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

export interface ProfitPeriod {
  key: string;
  label: string;
  purchases: number;
  revenue_eur: number;
  stripe_fees_eur: number;
  ai_cost_eur: number;
  profit_eur: number;
  generations: number;
  credits_sold: number;
  credits_spent: number;
  generation_earned_eur: number;
  generation_profit_eur: number;
}

export interface ProfitTier {
  tier: string;
  label: string;
  generations: number;
  credits_spent: number;
  ai_cost_eur: number;
  avg_cost_eur: number;
  earned_eur: number;
  profit_eur: number;
}

export interface AdminProfit {
  usd_to_eur: number;
  net_per_credit_eur: number;
  periods: ProfitPeriod[];
  tiers: ProfitTier[];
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
