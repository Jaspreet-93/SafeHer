import React, { useCallback, useEffect, useState } from 'react';
import {
  Copy,
  Eye,
  Loader2,
  Mail,
  MessageCircle,
  Navigation,
  ShieldOff,
  StopCircle,
} from 'lucide-react';
import { API_BASE_URL, buildWhatsAppUrl, parseUtcDate } from '../../config/api';
import { useAuth } from '../../contexts/AuthContext';
import { useGeolocation } from '../../hooks/useGeolocation';
import { ShareQRCode } from './ShareQRCode';

interface ShareSummary {
  id: string;
  label: string;
  message?: string | null;
  duration_mode: string;
  expires_at: string | null;
  is_active: boolean;
  last_location_at: string | null;
  last_accuracy_m: number | null;
  view_count: number;
}

export const LocationSharingPanel: React.FC = () => {
  const { token, isAuthenticated } = useAuth();
  const geo = useGeolocation(true);

  const [sessions, setSessions] = useState<ShareSummary[]>([]);
  const [label, setLabel] = useState('Live Walk Share');
  const [message, setMessage] = useState('');
  const [duration, setDuration] = useState<'15m' | '30m' | '1h' | 'manual'>('30m');
  const [notifyContacts, setNotifyContacts] = useState(true);
  const [notifyOfficer, setNotifyOfficer] = useState(false);
  const [createdUrl, setCreatedUrl] = useState<string | null>(null);
  const [createdMessage, setCreatedMessage] = useState<string>('');
  const [emailSummary, setEmailSummary] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [copiedKey, setCopiedKey] = useState<'link' | 'msg' | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [pingCount, setPingCount] = useState(0);
  const [lastPingAt, setLastPingAt] = useState<Date | null>(null);
  const [pingError, setPingError] = useState<string | null>(null);

  const loadSessions = useCallback(async () => {
    if (!token || !isAuthenticated) {
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      const res = await fetch(`${API_BASE_URL}/location/shares`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (res.ok) setSessions(await res.json());
    } finally {
      setLoading(false);
    }
  }, [token, isAuthenticated]);

  useEffect(() => {
    loadSessions();
  }, [loadSessions]);

  const activeIdsKey = sessions
    .filter((s) => s.is_active)
    .map((s) => s.id)
    .join(',');

  // Auto-push fresh GPS coordinates to active sharing sessions every 5s while panel is open
  useEffect(() => {
    if (!token || geo.latitude == null || geo.longitude == null || !activeIdsKey) return;
    const activeIds = activeIdsKey.split(',');
    let cancelled = false;

    const pushAll = async () => {
      for (const id of activeIds) {
        try {
          const res = await fetch(`${API_BASE_URL}/location/shares/${id}/ping`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
            body: JSON.stringify({
              latitude: geo.latitude,
              longitude: geo.longitude,
              accuracy_m: geo.accuracy,
            }),
          });
          if (cancelled) return;
          if (res.status === 410) {
            setPingError('A sharing session expired or was stopped.');
            void loadSessions();
            continue;
          }
          if (!res.ok) {
            setPingError(`Location sync failed (HTTP ${res.status}).`);
            continue;
          }
          setPingCount((c) => c + 1);
          setLastPingAt(new Date());
          setPingError(null);
        } catch {
          if (!cancelled) {
            setPingError('Network error while syncing live location.');
          }
        }
      }
    };

    void pushAll();
    const timer = setInterval(() => void pushAll(), 5000);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [token, geo.latitude, geo.longitude, geo.accuracy, activeIdsKey, loadSessions]);

  const buildShareText = (url: string, note: string, sessionLabel: string) => {
    const lines = [`SafeHer Live Location — ${sessionLabel}`];
    if (note.trim()) lines.push(`Message: ${note.trim()}`);
    if (geo.latitude != null && geo.longitude != null) {
      const sourceNote =
        geo.source === 'browser_gps' && geo.accuracy != null
          ? `GPS ±${Math.round(geo.accuracy)}m`
          : geo.source === 'ip_approximate'
            ? 'Approx IP location (not live GPS)'
            : 'Location attached';
      lines.push(`Accuracy: ${sourceNote}`);
    }
    lines.push(`Track live here: ${url}`);
    return lines.join('\n');
  };

  const handleCopy = async (text: string, key: 'link' | 'msg') => {
    try {
      await navigator.clipboard?.writeText(text);
      setCopiedKey(key);
      setTimeout(() => setCopiedKey(null), 2000);
    } catch {
      // Clipboard unavailable
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token) return;
    setNotice(null);
    setEmailSummary(null);
    setSubmitting(true);
    try {
      const res = await fetch(`${API_BASE_URL}/location/shares`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
        body: JSON.stringify({
          label: label.trim(),
          message: message.trim() || null,
          duration_mode: duration,
          latitude: geo.latitude,
          longitude: geo.longitude,
          accuracy_m: geo.accuracy,
          notify_contacts: notifyContacts,
          notify_officer: notifyOfficer,
        }),
      });
      const body = await res.json().catch(() => ({}));
      if (res.ok) {
        setCreatedUrl(body.share_url);
        setCreatedMessage(message.trim());
        setNotice(
          'Share link created! Copy it or send via WhatsApp now — tokens are stored hashed and never shown again.'
        );
        const sentList: string[] = body.emailed_recipients ?? [];
        const failList: string[] = body.email_failures ?? [];
        if (sentList.length > 0 || failList.length > 0) {
          const parts: string[] = [];
          if (sentList.length > 0) parts.push(`Email accepted by server for: ${sentList.join(', ')}`);
          if (failList.length > 0) parts.push(`Email failed: ${failList.join(', ')}`);
          setEmailSummary(parts.join(' | '));
        } else if (notifyContacts || notifyOfficer) {
          setEmailSummary('No eligible contact email found (add an email in Trusted Contacts).');
        }
        await loadSessions();
      } else {
        setNotice(body.message || 'Could not create share link.');
      }
    } finally {
      setSubmitting(false);
    }
  };

  const handleRevoke = async (id: string) => {
    if (!token) return;
    await fetch(`${API_BASE_URL}/location/shares/${id}`, {
      method: 'DELETE',
      headers: { Authorization: `Bearer ${token}` },
    });
    await loadSessions();
  };

  const handleStopAll = async () => {
    if (!token) return;
    await fetch(`${API_BASE_URL}/location/shares/stop-all`, {
      method: 'POST',
      headers: { Authorization: `Bearer ${token}` },
    });
    setCreatedUrl(null);
    setCreatedMessage('');
    setEmailSummary(null);
    setNotice('All active location sharing links have been revoked immediately.');
    await loadSessions();
  };

  if (!isAuthenticated) {
    return (
      <div className="bg-slate-800/60 border border-slate-700 rounded-2xl p-6 text-center text-sm text-slate-300">
        Sign in to create time-limited, revocable live location sharing links.
      </div>
    );
  }

  const activeCount = sessions.filter((s) => s.is_active).length;
  const isApprox = geo.source === 'ip_approximate' || geo.source === 'google_geolocation' || geo.source === 'manual';
  const shareText = createdUrl ? buildShareText(createdUrl, createdMessage, label) : '';
  const whatsappUrl = createdUrl ? buildWhatsAppUrl(shareText) : '';

  return (
    <div className="space-y-5 text-xs">
      {/* Live GPS Permission & Accuracy Bar */}
      <div
        className={`p-3.5 rounded-xl border flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 ${
          geo.source === 'browser_gps'
            ? 'bg-emerald-950/50 border-emerald-600/60 text-emerald-100'
            : geo.permissionState === 'denied' || geo.error
              ? 'bg-rose-950/50 border-rose-600/60 text-rose-100'
              : 'bg-amber-950/50 border-amber-500/60 text-amber-100'
        }`}
      >
        <div className="space-y-0.5">
          <div className="font-bold flex items-center gap-1.5 text-xs sm:text-sm">
            <Navigation className="w-4 h-4 shrink-0" />
            <span>
              {geo.source === 'browser_gps'
                ? `Live High-Accuracy GPS Ready (±${Math.round(geo.accuracy ?? 0)}m)`
                : geo.source === 'browser_network'
                  ? `Browser Network Location (±${Math.round(geo.accuracy ?? 0)}m)`
                  : isApprox
                    ? `Approximate Location Only${geo.cityLabel ? ` — ${geo.cityLabel}` : ''} (NOT live GPS)`
                    : geo.permissionState === 'denied'
                      ? 'Location Permission Blocked'
                      : geo.error || 'Waiting for Live GPS Permission…'}
            </span>
          </div>
          <p className="text-[11px] opacity-85">
            {geo.source === 'browser_gps'
              ? 'Real-time updates push every 10s while this tab stays open.'
              : 'Tap "Allow Live GPS" for accurate street-level location (phones provide best accuracy).'}
          </p>
        </div>
        {geo.source !== 'browser_gps' && (
          <button
            type="button"
            onClick={geo.requestPermission}
            className="w-full sm:w-auto shrink-0 px-4 py-2 rounded-lg bg-white text-slate-900 hover:bg-slate-100 font-bold text-xs cursor-pointer"
          >
            Allow Live GPS
          </button>
        )}
      </div>

      {activeCount > 0 && (
        <div className="p-3 rounded-xl bg-amber-900/40 border border-amber-500 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 text-amber-100">
          <div className="space-y-0.5">
            <span className="font-bold flex items-center gap-1.5">
              <Navigation className="w-4 h-4 animate-pulse" />
              {activeCount} active location sharing link(s)
            </span>
            <p className="text-[11px] opacity-90">
              {pingError
                ? `Sync warning: ${pingError}`
                : lastPingAt
                  ? `Synced ${pingCount} live update(s) · last at ${lastPingAt.toLocaleTimeString()}`
                  : geo.latitude != null
                    ? 'Sending initial coordinates…'
                    : 'Waiting for location fix to begin syncing…'}
            </p>
          </div>
          <button
            type="button"
            onClick={handleStopAll}
            className="w-full sm:w-auto px-3 py-2 rounded-lg bg-rose-600 hover:bg-rose-500 text-white font-bold inline-flex items-center justify-center gap-1 cursor-pointer"
          >
            <StopCircle className="w-3.5 h-3.5" /> Stop All Sharing
          </button>
        </div>
      )}

      {notice && (
        <div className="p-4 rounded-xl bg-slate-800 border border-slate-600 text-slate-200 space-y-3">
          <p className="text-xs sm:text-sm font-medium">{notice}</p>
          {emailSummary && (
            <p className="text-[11px] text-sky-300 flex items-start gap-1.5">
              <Mail className="w-3.5 h-3.5 shrink-0 mt-0.5" />
              <span>{emailSummary}</span>
            </p>
          )}
          {createdUrl && (
            <div className="space-y-2.5">
              <div className="flex flex-col sm:flex-row gap-2">
                <input
                  readOnly
                  value={createdUrl}
                  className="flex-1 rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-white font-mono text-[11px]"
                />
                <button
                  type="button"
                  onClick={() => handleCopy(createdUrl, 'link')}
                  className="px-3 py-2 rounded-lg bg-slate-700 hover:bg-slate-600 text-white font-bold inline-flex items-center justify-center gap-1.5 cursor-pointer"
                >
                  <Copy className="w-3.5 h-3.5" />
                  {copiedKey === 'link' ? 'Copied!' : 'Copy Link'}
                </button>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                <a
                  href={whatsappUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="py-2.5 px-4 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white font-bold inline-flex items-center justify-center gap-2 transition-colors"
                >
                  <MessageCircle className="w-4 h-4" />
                  Send on WhatsApp
                </a>
                <button
                  type="button"
                  onClick={() => handleCopy(shareText, 'msg')}
                  className="py-2.5 px-4 rounded-lg bg-sky-600 hover:bg-sky-500 text-white font-bold inline-flex items-center justify-center gap-2 cursor-pointer transition-colors"
                >
                  <Copy className="w-4 h-4" />
                  {copiedKey === 'msg' ? 'Message Copied!' : 'Copy Message + Link'}
                </button>
              </div>
              <ShareQRCode
                url={createdUrl}
                label="Scan to open this live location share"
                defaultOpen={true}
                dark={true}
              />
              <p className="text-[11px] text-slate-400">
                WhatsApp opens with your message &amp; link pre-filled — tap Send inside WhatsApp to deliver.
              </p>
            </div>
          )}
        </div>
      )}

      <form onSubmit={handleCreate} className="bg-slate-800/70 border border-slate-700 rounded-2xl p-4 sm:p-5 space-y-4">
        <h2 className="text-sm sm:text-base font-black text-white">Share Live Location with a Message</h2>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <input
            required
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            placeholder="Session label (e.g. Auto ride home)"
            className="sm:col-span-2 rounded-lg bg-slate-900 border border-slate-700 px-3 py-2.5 text-white text-xs sm:text-sm"
          />
          <select
            value={duration}
            onChange={(e) => setDuration(e.target.value as '15m' | '30m' | '1h' | 'manual')}
            className="rounded-lg bg-slate-900 border border-slate-700 px-3 py-2.5 text-white text-xs sm:text-sm"
          >
            <option value="15m">15 minutes</option>
            <option value="30m">30 minutes</option>
            <option value="1h">1 hour</option>
            <option value="manual">Until I stop</option>
          </select>
        </div>

        <div className="space-y-1">
          <label className="text-[11px] font-semibold text-slate-300">
            Message for family / friend / officer (optional)
          </label>
          <textarea
            rows={2}
            maxLength={500}
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            placeholder="e.g. Heading home by auto — please keep an eye on my live link until I reach."
            className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-white text-xs sm:text-sm resize-none"
          />
          <div className="text-[10px] text-slate-400 text-right">{message.length}/500</div>
        </div>

        <div className="flex flex-col sm:flex-row sm:items-center gap-3 text-xs text-slate-200">
          <label className="inline-flex items-center gap-2 cursor-pointer">
            <input
              type="checkbox"
              checked={notifyContacts}
              onChange={(e) => setNotifyContacts(e.target.checked)}
              className="rounded border-slate-600 accent-emerald-500"
            />
            <span>Email trusted contacts (with message &amp; link)</span>
          </label>
          <label className="inline-flex items-center gap-2 cursor-pointer">
            <input
              type="checkbox"
              checked={notifyOfficer}
              onChange={(e) => setNotifyOfficer(e.target.checked)}
              className="rounded border-slate-600 accent-emerald-500"
            />
            <span>Copy Safety Officer</span>
          </label>
        </div>

        <button
          type="submit"
          disabled={submitting}
          className="w-full sm:w-auto px-5 py-2.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-60 text-white font-bold text-xs sm:text-sm cursor-pointer inline-flex items-center justify-center gap-2"
        >
          {submitting ? <Loader2 className="w-4 h-4 animate-spin" /> : <Navigation className="w-4 h-4" />}
          Start Live Sharing
        </button>
      </form>

      {loading ? (
        <div className="py-8 flex justify-center">
          <Loader2 className="w-6 h-6 animate-spin text-emerald-400" />
        </div>
      ) : sessions.length === 0 ? (
        <div className="py-8 text-center text-slate-400 bg-slate-800/40 rounded-2xl border border-slate-700">
          No sharing sessions created.
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
          {sessions.map((s) => (
            <div
              key={s.id}
              className="bg-slate-800/70 border border-slate-700 rounded-xl p-4 flex flex-col justify-between gap-3"
            >
              <div className="space-y-1">
                <div className="font-bold text-white text-sm">{s.label}</div>
                {s.message && (
                  <p className="text-slate-300 text-xs bg-slate-900/70 border-l-2 border-sky-400 px-2.5 py-1.5 rounded-r">
                    {s.message}
                  </p>
                )}
                <div className="text-slate-400 flex flex-wrap gap-3 pt-1">
                  <span className={s.is_active ? 'text-emerald-400 font-semibold' : ''}>
                    {s.is_active ? 'Active' : 'Stopped/Expired'}
                  </span>
                  <span>
                    {s.expires_at
                      ? `Expires ${parseUtcDate(s.expires_at).toLocaleTimeString()}`
                      : 'Manual stop'}
                  </span>
                  <span className="inline-flex items-center gap-1">
                    <Eye className="w-3 h-3" /> {s.view_count} views
                  </span>
                </div>
              </div>
              {s.is_active && (
                <button
                  type="button"
                  onClick={() => handleRevoke(s.id)}
                  className="w-full sm:w-auto self-start px-3 py-2 rounded-lg bg-rose-700 hover:bg-rose-600 text-white font-bold inline-flex items-center justify-center gap-1 cursor-pointer"
                >
                  <ShieldOff className="w-3.5 h-3.5" /> Stop Sharing
                </button>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
