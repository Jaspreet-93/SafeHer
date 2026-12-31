/**
 * SharedLocationPage — Public viewer for standalone expiring sharing links: /shared/<token>
 * Enforces honest age/accuracy/stale display and 410 Gone expired/revoked state.
 */
import React, { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, Clock, Loader2, MessageSquare, Navigation, Phone, RefreshCw, Shield } from 'lucide-react';
import { API_BASE_URL, parseUtcDate } from '../../config/api';
import { LiveTrackingMap, TrailPoint } from './LiveTrackingMap';

interface SharedPayload {
  label: string;
  message?: string | null;
  latitude: number | null;
  longitude: number | null;
  accuracy_m: number | null;
  last_location_at: string | null;
  age_seconds: number | null;
  is_stale: boolean;
  expires_at: string | null;
  status_notice: string;
}

interface SharedLocationPageProps {
  token: string;
}

export const SharedLocationPage: React.FC<SharedLocationPageProps> = ({ token }) => {
  const [data, setData] = useState<SharedPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadShared = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE_URL}/location/shared/${encodeURIComponent(token)}`);
      if (!res.ok) {
        if (res.status === 410) {
          throw new Error('This location sharing link has expired or was revoked.');
        }
        if (res.status === 404) {
          throw new Error('This location sharing link does not exist.');
        }
        throw new Error(`Unable to load location (HTTP ${res.status}).`);
      }
      setData(await res.json());
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load shared location.');
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    loadShared();
    const poll = setInterval(loadShared, 5000);
    return () => clearInterval(poll);
  }, [loadShared]);

  if (loading) {
    return (
      <div className="min-h-screen bg-slate-900 flex items-center justify-center">
        <Loader2 className="w-10 h-10 text-emerald-400 animate-spin" />
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="min-h-screen bg-slate-900 text-white flex items-center justify-center p-6">
        <div className="max-w-sm text-center space-y-4">
          <AlertTriangle className="w-12 h-12 mx-auto text-rose-400" />
          <h1 className="text-xl font-black">Sharing Link Unavailable</h1>
          <p className="text-xs text-slate-400">{error}</p>
          <a
            href="tel:112"
            className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-rose-600 hover:bg-rose-500 text-white font-bold text-xs"
          >
            <Phone className="w-4 h-4" /> Call 112 Emergency
          </a>
        </div>
      </div>
    );
  }

  const trail: TrailPoint[] =
    data.latitude != null && data.longitude != null && data.last_location_at
      ? [
          {
            id: 'latest',
            latitude: data.latitude,
            longitude: data.longitude,
            sequence: 0,
            recorded_at: data.last_location_at,
            accuracy_metres: data.accuracy_m,
          },
        ]
      : [];

  return (
    <div className="min-h-screen bg-slate-900 text-white flex flex-col">
      <div className="bg-slate-800 border-b border-slate-700 px-4 py-3">
        <div className="max-w-4xl mx-auto flex flex-wrap items-center justify-between gap-2 text-xs">
          <div className="flex items-center gap-2">
            <Shield className="w-5 h-5 text-emerald-400" />
            <div>
              <p className="font-black text-sm">{data.label}</p>
              <p className="text-slate-400 text-[11px]">{data.status_notice}</p>
            </div>
          </div>
          <div className="flex items-center gap-3">
            {data.accuracy_m != null && (
              <span className="text-slate-300">±{Math.round(data.accuracy_m)}m</span>
            )}
            {data.expires_at && (
              <span className="inline-flex items-center gap-1 text-slate-300">
                <Clock className="w-3.5 h-3.5" />
                Expires {parseUtcDate(data.expires_at).toLocaleTimeString()}
              </span>
            )}
            <button
              type="button"
              onClick={() => void loadShared()}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-slate-700 hover:bg-slate-600 text-white font-semibold cursor-pointer"
            >
              <RefreshCw className="w-3 h-3" /> Refresh
            </button>
          </div>
        </div>
      </div>

      {data.message && (
        <div className="bg-sky-950/60 border-b border-sky-700/60 px-4 py-2.5 text-xs sm:text-sm text-sky-100">
          <div className="max-w-4xl mx-auto flex items-start gap-2">
            <MessageSquare className="w-4 h-4 text-sky-300 shrink-0 mt-0.5" />
            <span>{data.message}</span>
          </div>
        </div>
      )}

      {data.is_stale && (
        <div className="bg-amber-900/50 border-b border-amber-600/60 px-4 py-2 text-xs text-amber-100">
          <div className="max-w-4xl mx-auto flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 text-amber-300 shrink-0" />
            <span>Stale location ({data.age_seconds}s old). Do not treat as guaranteed live.</span>
          </div>
        </div>
      )}

      <div className="flex-1 p-4">
        <div className="max-w-4xl mx-auto w-full" style={{ height: '65vh', minHeight: '460px' }}>
          {trail.length > 0 ? (
            <LiveTrackingMap trail={trail} />
          ) : (
            <div className="w-full h-full bg-slate-800 rounded-2xl border border-slate-700 flex items-center justify-center p-6 text-center text-slate-400 text-xs">
              <div>
                <Navigation className="w-10 h-10 mx-auto mb-2 opacity-30" />
                <p className="font-semibold text-slate-200">Waiting for initial GPS fix…</p>
                <p className="mt-1">The sharer has not granted or transmitted coordinates yet.</p>
              </div>
            </div>
          )}
        </div>
      </div>

      <div className="p-4 border-t border-slate-800">
        <div className="max-w-4xl mx-auto flex flex-col sm:flex-row gap-3">
          {data.latitude != null && data.longitude != null && (
            <a
              href={`https://www.google.com/maps?q=${data.latitude},${data.longitude}`}
              target="_blank"
              rel="noopener noreferrer"
              className="flex-1 py-3 rounded-xl bg-blue-600 hover:bg-blue-500 text-white font-bold text-xs text-center"
            >
              Open in Google Maps
            </a>
          )}
          <a
            href="tel:112"
            className="flex-1 py-3 rounded-xl bg-rose-600 hover:bg-rose-500 text-white font-bold text-xs text-center inline-flex items-center justify-center gap-1.5"
          >
            <Phone className="w-4 h-4" /> Call 112
          </a>
        </div>
      </div>
    </div>
  );
};
