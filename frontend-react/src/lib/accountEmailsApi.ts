import { apiFetch } from './api';

/** The account emails' endpoints (backend main.py "Account emails"). */

export const stopAccountEmails = (token: string) =>
  apiFetch<{ ok: boolean }>('/emails/unsubscribe', { method: 'POST', body: JSON.stringify({ token }) });

export const getAccountEmails = () =>
  apiFetch<{ account_emails: boolean }>('/user/email-preferences');

export const setAccountEmails = (on: boolean) =>
  apiFetch<{ account_emails: boolean }>('/user/email-preferences', {
    method: 'PATCH',
    body: JSON.stringify({ account_emails: on }),
  });
