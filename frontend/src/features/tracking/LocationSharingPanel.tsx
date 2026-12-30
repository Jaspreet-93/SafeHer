import React, { useCallback, useEffect, useState } from 'react';
import { Copy, Eye, Loader2, Navigation, ShieldOff, StopCircle } from 'lucide-react';
import { API_BASE_URL } from '../../config/api';
import { useAuth } from '../../contexts/AuthContext';
import { useGeolocation } from '../../hooks/useGeolocation';

interface ShareSummary {
  id: string;
  label: string;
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
  const [duration, setDuration] = useState<'15m' | '30m' | '1h' | 'manual'>('30m');
  const [createdUrl, setCreatedUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [notice, setNotice] = useState<string | null>(null);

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

  // Auto-push fresh GPS coordinates to active sharing sessions every 10s while panel is open
  useEffect(() => {
    if (!token || geo.latitude == null || geo.longitude == null || !activeIdsKey) return;
    const activeIds = activeIdsKey.split(',');

    const pushAll = () => {
      activeIds.forEach((id) => {
        void fetch(`${API_BASE_URL}/location/shares/${id}/ping`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
          body: JSON.stringify({
            latitude: geo.latitude,
            longitude: geo.longitude,
            accuracy_m: geo.accuracy,
          }),
        });
      });
    };

    pushAll();
    const timer = setInterval(pushAll, 10000);
    return () => clearInterval(timer);
  }, [token, geo.latitude, geo.longitude, geo.accuracy, activeIdsKey]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token) return;
    setNotice(null);
    const res = await fetch(`${API_BASE_URL}/location/shares`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
      body: JSON.stringify({
        label: label.trim(),
        duration_mode: duration,
        latitude: geo.latitude,
        longitude: geo.longitude,
        accuracy_m: geo.accuracy,
      }),
    });
    const body = await res.json().catch(() => ({}));
    if (res.ok) {
      setCreatedUrl(body.share_url);
      setNotice('Share link created! Copy it now — tokens are stored hashed and never shown again.');
      await loadSessions();
    } else {
      setNotice(body.message || 'Could not create share link.');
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

  return (
    <div className="space-y-5 text-xs">
      {activeCount > 0 && (
        <div className="p-3 rounded-xl bg-amber-900/40 border border-amber-500 flex flex-wrap items-center justify-between gap-2 text-amber-100">
          <span className="font-bold flex items-center gap-1.5">
            <Navigation className="w-4 h-4 animate-pulse" />
            {activeCount} active location sharing link(s)
          </span>
          <button
            type="button"
            onClick={handleStopAll}
            className="px-3 py-1.5 rounded-lg bg-rose-600 hover:bg-rose-500 text-white font-bold inline-flex items-center gap-1 cursor-pointer"
          >
            <StopCircle className="w-3.5 h-3.5" /> Stop All Sharing
          </button>
        </div>
      )}

      {notice && (
        <div className="p-3 rounded-xl bg-slate-800 border border-slate-600 text-slate-200 space-y-2">
          <p>{notice}</p>
          {createdUrl && (
            <div className="flex gap-2">
              <input readOnly value={createdUrl} className="flex-1 rounded-lg bg-slate-900 border border-slate-700 px-3 py-1.5 text-white font-mono text-[11px]" />
              <button
                type="button"
                onClick={() => navigator.clipboard?.writeText(createdUrl)}
                className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white font-bold inline-flex items-center gap-1 cursor-pointer"
              >
                <Copy className="w-3.5 h-3.5" /> Copy
              </button>
            </div>
          )}
        </div>
      )}

      <form onSubmit={handleCreate} className="bg-slate-800/70 border border-slate-700 rounded-2xl p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-black text-white">Create Temporary Share Link</h2>
          <span className={`text-[11px] font-semibold ${geo.latitude != null ? 'text-emerald-400' : geo.error ? 'text-rose-400' : 'text-amber-300'}`}>
            {geo.latitude != null
              ? `GPS ready (±${Math.round(geo.accuracy ?? 0)}m)`
              : geo.error
                ? geo.error
                : 'Acquiring GPS…'}
          </span>
        </div>
        <div className="flex flex-wrap gap-3">
          <input
            required
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            className="flex-1 min-w-[180px] rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-white"
          />
          <select
            value={duration}
            onChange={(e) => setDuration(e.target.value as '15m' | '30m' | '1h' | 'manual')}
            className="rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-white"
          >
            <option value="15m">15 minutes</option>
            <option value="30m">30 minutes</option>
            <option value="1h">1 hour</option>
            <option value="manual">Until I stop</option>
          </select>
          <button type="submit" className="px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white font-bold cursor-pointer">
            Start Sharing
          </button>
        </div>
      </form>

      {loading ? (
        <div className="py-8 flex justify-center"><Loader2 className="w-6 h-6 animate-spin text-emerald-400" /></div>
      ) : sessions.length === 0 ? (
        <div className="py-8 text-center text-slate-400 bg-slate-800/40 rounded-2xl border border-slate-700">
          No sharing sessions created.
        </div>
      ) : (
        <div className="space-y-2">
          {sessions.map((s) => (
            <div key={s.id} className="bg-slate-800/70 border border-slate-700 rounded-xl p-4 flex flex-wrap items-center justify-between gap-2">
              <div>
                <div className="font-bold text-white text-sm">{s.label}</div>
                <div className="text-slate-400 flex flex-wrap gap-3 mt-0.5">
                  <span>{s.is_active ? 'Active' : 'Stopped/Expired'}</span>
                  <span>{s.expires_at ? `Expires ${new Date(s.expires_at).toLocaleTimeString()}` : 'Manual stop'}</span>
                  <span className="inline-flex items-center gap-1"><Eye className="w-3 h-3" /> {s.view_count} views</span>
                </div>
              </div>
              {s.is_active && (
                <button
                  type="button"
                  onClick={() => handleRevoke(s.id)}
                  className="px-3 py-1.5 rounded-lg bg-rose-700 hover:bg-rose-600 text-white font-bold inline-flex items-center gap-1 cursor-pointer"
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
