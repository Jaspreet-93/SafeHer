/**
 * Centralized frontend API base URL and HTML/URL safety helpers.
 */
const defaultHost =
  typeof window !== 'undefined' && window.location.hostname
    ? window.location.hostname
    : 'localhost';
const rawBase =
  import.meta.env.VITE_API_BASE_URL ?? `http://${defaultHost}:8000/api/v1`;

export const API_BASE_URL = rawBase.replace(/\/+$/, '');

export function escapeHtml(value: string | null | undefined): string {
  if (!value) return '';
  return String(value)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

export function sanitizeTelHref(phone: string | null | undefined): string {
  if (!phone) return '';
  return phone.replace(/[^\d+\-\s()]/g, '');
}
