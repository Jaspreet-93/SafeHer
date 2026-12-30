import { describe, expect, it } from 'vitest';
import { API_BASE_URL, escapeHtml, sanitizeTelHref } from './api';

describe('frontend safety helpers', () => {
  it('escapes HTML special characters to prevent Leaflet/DOM XSS', () => {
    const raw = `<img src=x onerror="alert('xss')">&`;
    expect(escapeHtml(raw)).toBe(
      '&lt;img src=x onerror=&quot;alert(&#39;xss&#39;)&quot;&gt;&amp;'
    );
    expect(escapeHtml(null)).toBe('');
    expect(escapeHtml(undefined)).toBe('');
  });

  it('sanitizes tel: links while preserving valid dial characters', () => {
    expect(sanitizeTelHref('+91 112')).toBe('+91 112');
    expect(sanitizeTelHref('112;javascript:alert(1)')).toBe('112(1)');
    expect(sanitizeTelHref('(+91) 98765-43210')).toBe('(+91) 98765-43210');
    expect(sanitizeTelHref(null)).toBe('');
  });

  it('exposes a normalized API_BASE_URL without trailing slash', () => {
    expect(API_BASE_URL.endsWith('/')).toBe(false);
    expect(API_BASE_URL).toContain('/api/v1');
  });
});
