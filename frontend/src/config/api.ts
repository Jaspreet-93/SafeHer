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

/** Parses ISO timestamps, treating timezone-less strings (e.g. SQLite UTC) as UTC. */
export function parseUtcDate(iso: string): Date {
  const normalized = /[zZ]|[+-]\d{2}:?\d{2}$/.test(iso) ? iso : `${iso}Z`;
  return new Date(normalized);
}

/**
 * Builds an official WhatsApp deep-link (works on mobile WhatsApp app & WhatsApp Web).
 * Safe client-side handoff — the user explicitly taps Send inside WhatsApp.
 */
export function buildWhatsAppUrl(message: string, phone?: string | null): string {
  const encoded = encodeURIComponent(message);
  if (!phone) {
    return `https://wa.me/?text=${encoded}`;
  }
  let digits = phone.replace(/\D/g, '');
  if (digits.length === 10) {
    digits = `91${digits}`;
  }
  return digits ? `https://wa.me/${digits}?text=${encoded}` : `https://wa.me/?text=${encoded}`;
}
