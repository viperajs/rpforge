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
  model?: string;   // Anthropic model id that produced this resource
}

/** ScriptForge model tier (from GET /models/tiers). */
export interface ModelTier {
  credits: number;
  label: string;
  model: string;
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

export interface CreditPack {
  credits: number;
  amount_cents: number;
  label: string;
}
