import { apiFetch } from './api';

/** Customer feedback (2026-10-03): a rating under every built or converted
 * resource, and the one-time product survey sent by email (backend
 * feedback_store.py). Credits are never involved — answering earns nothing. */

export type Rating = 'up' | 'down';
export type RanOnServer = 'yes' | 'no' | 'not_tried';
export type PurchaseStatus = 'bought' | 'plan_to' | 'no';
export type Blocker = 'price' | 'script_quality' | 'not_needed' | 'missing_feature' | 'other';
export type SurveyStatus = 'open' | 'answered' | 'expired';

/** Rating comment and the survey's "improve" text — backend TEXT_MAX_LEN. */
export const FEEDBACK_TEXT_MAX = 1000;

/** The caller's own rating of one generation (feedback_store.serialize_feedback). */
export interface GenerationFeedback {
  rating: Rating;
  ran_on_server: RanOnServer | null;
  comment: string | null;
  updated_at: string;
}

/** A save always sends all three fields: it replaces the whole rating. */
export interface RatingBody {
  rating: Rating;
  ran_on_server: RanOnServer | null;
  comment: string | null;
}

export interface SurveyAnswer {
  usefulness: number; // 1–5
  purchase_status: PurchaseStatus;
  /** Ignored (stored as null) when purchase_status is 'bought'. */
  blocker: Blocker | null;
  improve: string | null;
}

/** 404 unless it is the caller's own generation with a usable result. */
export const rateGeneration = (id: number, body: RatingBody) =>
  apiFetch<GenerationFeedback & { generation_id: number }>(`/generations/${id}/feedback`, {
    method: 'POST',
    body: JSON.stringify(body),
  });

// The survey token always travels in the request body, never in an API URL,
// so it can't end up in an access log. 404 = no survey has that token.
export const lookupSurvey = (token: string) =>
  apiFetch<{ status: SurveyStatus }>('/survey/lookup', {
    method: 'POST',
    body: JSON.stringify({ token }),
  });

/** 404 unknown link, 409 already answered, 410 expired. */
export const answerSurvey = (token: string, answer: SurveyAnswer) =>
  apiFetch<{ ok: true }>('/survey/answer', {
    method: 'POST',
    body: JSON.stringify({ token, ...answer }),
  });
