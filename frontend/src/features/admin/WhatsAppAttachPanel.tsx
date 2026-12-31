import React, { useCallback, useEffect, useState } from 'react';
import {
  CheckCircle2,
  ExternalLink,
  Loader2,
  MessageCircle,
  Send,
  Unplug,
  XCircle,
} from 'lucide-react';
import { API_BASE_URL } from '../../config/api';
import { useAuth } from '../../contexts/AuthContext';

interface WhatsAppStatus {
  provider: string;
  connected: boolean;
  phone_number_id: string;
  token_configured: boolean;
  app_secret_configured: boolean;
  verify_token_configured: boolean;
  template_name: string;
  template_lang: string;
  api_version: string;
  webhook_path: string;
}

export const WhatsAppAttachPanel: React.FC = () => {
  const { token } = useAuth();
  const [status, setStatus] = useState<WhatsAppStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [feedback, setFeedback] = useState<{ ok: boolean; text: string } | null>(null);

  const [phoneNumberId, setPhoneNumberId] = useState('');
  const [accessToken, setAccessToken] = useState('');
  const [templateName, setTemplateName] = useState('');
  const [templateLang, setTemplateLang] = useState('en');
  const [verifyToken, setVerifyToken] = useState('');
  const [appSecret, setAppSecret] = useState('');
  const [testPhone, setTestPhone] = useState('');

  const loadStatus = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    try {
      const res = await fetch(`${API_BASE_URL}/admin/whatsapp/status`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (res.ok) {
        const data: WhatsAppStatus = await res.json();
        setStatus(data);
        setPhoneNumberId(data.phone_number_id || '');
        setTemplateName(data.template_name || '');
        setTemplateLang(data.template_lang || 'en');
      }
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    loadStatus();
  }, [loadStatus]);

  const handleAttach = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token) return;
    setSaving(true);
    setFeedback(null);
    try {
      const res = await fetch(`${API_BASE_URL}/admin/whatsapp/configure`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          phone_number_id: phoneNumberId.trim(),
          access_token: accessToken.trim() || undefined,
          template_name: templateName.trim() || undefined,
          template_lang: templateLang.trim() || 'en',
          verify_token: verifyToken.trim() || undefined,
          app_secret: appSecret.trim() || undefined,
        }),
      });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) {
        setFeedback({ ok: false, text: body.detail || body.message || 'Could not attach WhatsApp.' });
        return;
      }
      setAccessToken('');
      setVerifyToken('');
      setAppSecret('');
      setStatus(body);
      setFeedback({
        ok: true,
        text: 'WhatsApp Business Cloud API attached! Use Send Test below to confirm live Meta delivery.',
      });
    } finally {
      setSaving(false);
    }
  };

  const handleDisconnect = async () => {
    if (!token) return;
    setSaving(true);
    setFeedback(null);
    try {
      const res = await fetch(`${API_BASE_URL}/admin/whatsapp/disconnect`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}` },
      });
      if (res.ok) {
        setStatus(await res.json());
        setPhoneNumberId('');
        setTemplateName('');
        setFeedback({ ok: true, text: 'WhatsApp disconnected. Reverted to [MOCK] mode.' });
      }
    } finally {
      setSaving(false);
    }
  };

  const handleTest = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !testPhone.trim()) return;
    setTesting(true);
    setFeedback(null);
    try {
      const res = await fetch(`${API_BASE_URL}/admin/whatsapp/test`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ to_phone: testPhone.trim() }),
      });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) {
        setFeedback({ ok: false, text: body.detail || body.message || 'Test request failed.' });
        return;
      }
      if (body.success) {
        setFeedback({
          ok: true,
          text: `Accepted by Meta Cloud API (status: ${body.status}, id: ${body.message_id || 'n/a'}). Check the recipient's WhatsApp.`,
        });
      } else {
        setFeedback({
          ok: false,
          text: `Meta rejected test (${body.error_code || 'error'}): ${body.error_message || 'Unknown error'}`,
        });
      }
    } finally {
      setTesting(false);
    }
  };

  return (
    <div className="p-4 sm:p-5 rounded-2xl bg-slate-800/80 border border-slate-700 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-sm sm:text-base font-black text-white flex items-center gap-2">
            <MessageCircle className="w-5 h-5 text-emerald-400" />
            Attach WhatsApp (Official Meta Cloud API)
          </h2>
          <p className="text-[11px] text-slate-400 mt-0.5">
            Uses official Meta API credentials (never unofficial QR bots that risk account bans). Secrets stay backend-only.
          </p>
        </div>
        {loading ? (
          <Loader2 className="w-4 h-4 animate-spin text-slate-400" />
        ) : status?.connected ? (
          <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-emerald-950 border border-emerald-600 text-emerald-200 text-[11px] font-bold">
            <CheckCircle2 className="w-3.5 h-3.5" /> Attached · Live API
          </span>
        ) : (
          <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-amber-950 border border-amber-600 text-amber-200 text-[11px] font-bold">
            <XCircle className="w-3.5 h-3.5" /> Not Attached · [MOCK]
          </span>
        )}
      </div>

      <div className="text-[11px] text-slate-300 bg-slate-900/60 border border-slate-700 rounded-xl p-3 flex flex-wrap items-center justify-between gap-2">
        <span>
          Get free test credentials from <strong>Meta Developers → My App → WhatsApp → API Setup</strong>. Webhook path:{' '}
          <code className="text-sky-300">{status?.webhook_path ?? '/api/v1/webhooks/whatsapp'}</code>
        </span>
        <a
          href="https://developers.facebook.com/apps/"
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-1 text-emerald-300 hover:underline font-semibold"
        >
          Open Meta Developers <ExternalLink className="w-3 h-3" />
        </a>
      </div>

      {feedback && (
        <div
          className={`p-3 rounded-xl border text-xs ${
            feedback.ok
              ? 'bg-emerald-950/60 border-emerald-600/60 text-emerald-100'
              : 'bg-rose-950/60 border-rose-600/60 text-rose-100'
          }`}
        >
          {feedback.text}
        </div>
      )}

      <form onSubmit={handleAttach} className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <div className="space-y-1">
          <label className="text-[11px] font-semibold text-slate-300">Phone Number ID *</label>
          <input
            required
            value={phoneNumberId}
            onChange={(e) => setPhoneNumberId(e.target.value)}
            placeholder="e.g. 123456789012345"
            className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-white text-xs"
          />
        </div>
        <div className="space-y-1">
          <label className="text-[11px] font-semibold text-slate-300">
            Access Token {status?.token_configured ? '(saved — leave blank to keep)' : '*'}
          </label>
          <input
            type="password"
            required={!status?.token_configured}
            value={accessToken}
            onChange={(e) => setAccessToken(e.target.value)}
            placeholder={status?.token_configured ? '••••••••••••' : 'Paste Meta WhatsApp access token'}
            className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-white text-xs"
          />
        </div>
        <div className="space-y-1">
          <label className="text-[11px] font-semibold text-slate-300">
            Approved Template Name (optional, recommended)
          </label>
          <input
            value={templateName}
            onChange={(e) => setTemplateName(e.target.value)}
            placeholder="e.g. safeher_sos_alert"
            className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-white text-xs"
          />
        </div>
        <div className="space-y-1">
          <label className="text-[11px] font-semibold text-slate-300">Template Language</label>
          <input
            value={templateLang}
            onChange={(e) => setTemplateLang(e.target.value)}
            placeholder="en"
            className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-white text-xs"
          />
        </div>
        <div className="space-y-1">
          <label className="text-[11px] font-semibold text-slate-300">
            Webhook Verify Token {status?.verify_token_configured ? '(saved)' : '(optional)'}
          </label>
          <input
            type="password"
            value={verifyToken}
            onChange={(e) => setVerifyToken(e.target.value)}
            placeholder="Random secret for Meta webhook GET"
            className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-white text-xs"
          />
        </div>
        <div className="space-y-1">
          <label className="text-[11px] font-semibold text-slate-300">
            Meta App Secret {status?.app_secret_configured ? '(saved)' : '(optional)'}
          </label>
          <input
            type="password"
            value={appSecret}
            onChange={(e) => setAppSecret(e.target.value)}
            placeholder="Verifies X-Hub-Signature-256 webhooks"
            className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-white text-xs"
          />
        </div>
        <div className="sm:col-span-2 flex flex-wrap gap-2 pt-1">
          <button
            type="submit"
            disabled={saving}
            className="px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-60 text-white font-bold text-xs inline-flex items-center gap-1.5 cursor-pointer"
          >
            {saving ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <MessageCircle className="w-3.5 h-3.5" />}
            Attach &amp; Save WhatsApp
          </button>
          {status?.connected && (
            <button
              type="button"
              disabled={saving}
              onClick={handleDisconnect}
              className="px-4 py-2 rounded-lg bg-rose-800 hover:bg-rose-700 disabled:opacity-60 text-white font-bold text-xs inline-flex items-center gap-1.5 cursor-pointer"
            >
              <Unplug className="w-3.5 h-3.5" /> Disconnect
            </button>
          )}
        </div>
      </form>

      {status?.connected && (
        <form onSubmit={handleTest} className="pt-3 border-t border-slate-700 flex flex-col sm:flex-row gap-2">
          <input
            required
            value={testPhone}
            onChange={(e) => setTestPhone(e.target.value)}
            placeholder="Test recipient phone (e.g. 9876543210)"
            className="flex-1 rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-white text-xs"
          />
          <button
            type="submit"
            disabled={testing}
            className="px-4 py-2 rounded-lg bg-sky-600 hover:bg-sky-500 disabled:opacity-60 text-white font-bold text-xs inline-flex items-center justify-center gap-1.5 cursor-pointer"
          >
            {testing ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Send className="w-3.5 h-3.5" />}
            Send Test WhatsApp
          </button>
        </form>
      )}
    </div>
  );
};
