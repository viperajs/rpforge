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
}

export interface ConvertOutput {
  converted_code: string;
  from_framework: string;
  to_framework: string;
  changes_text?: string;
  validated?: boolean;
  validation_errors?: string[];
}

export interface Generation<T = any> {
  id: number;
  type: 'lore' | 'mission' | 'npc' | 'business' | 'script' | 'convert' | string;
  input_params: Record<string, any>;
  output: T | null;
  created_at: string;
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
}

export interface CreditPack {
  credits: number;
  amount_cents: number;
  label: string;
}
