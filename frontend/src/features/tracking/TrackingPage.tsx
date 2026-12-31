/**
 * TrackingPage — Phase 5
 * Read-only live location view for emergency contacts.
 * Accessed via share link: /track?incident=<id>&token=<share_token>
 * No authentication required — share_token is the credential.
 */
import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  Loader2,
  Navigation,
  Phone,
  RefreshCw,
  Shield,
  Wifi,
  WifiOff,
} from 'lucide-react';
import { LiveTrackingMap, TrailPoint } from './LiveTrackingMap';
import { API_BASE_URL as API_BASE, parseUtcDate } from '../../config/api';

const POLL_INTERVAL_MS = 5000;

interface SafetyData {
  safety_score: number;
  nearest_safe_place_name: string | null;
  nearest_safe_place_id: string | null;
  total_pings: number;
  avg_distance_to_safe_place_km: number | null;
  min_distance_to_safe_place_km: number | null;
}

export const TrackingPage: React.FC = () => {
  // Parse URL params: /track?incident=<id>&token=<share_token>
  const params = new URLSearchParams(window.location.search);
  const incidentId = params.get('incident');
  const shareToken = params.get('token');

  const [trail, setTrail] = useState<TrailPoint[]>([]);
  const [triggerFallback, setTriggerFallback] = useState<TrailPoint | null>(null);
  const [incidentStatus, setIncidentStatus] = useState<string | null>(null);
  const [safety, setSafety] = useState<SafetyData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null);
  const [sseConnected, setSseConnected] = useState(false);
  const [nowMs, setNowMs] = useState(Date.now());
  const eventSourceRef = useRef<EventSource | null>(null);

  useEffect(() => {
    const t = setInterval(() => setNowMs(Date.now()), 5000);
    return () => clearInterval(t);
  }, []);

  const fetchTrail = useCallback(async () => {
    if (!incidentId || !shareToken) return;
    try {
      const res = await fetch(
        `${API_BASE}/incidents/${incidentId}/location/trail?share_token=${encodeURIComponent(shareToken)}&limit=200`
      );
      if (!res.ok) throw new Error(res.status === 403 ? 'Invalid tracking link.' : `Error ${res.status}`);
      const data = await res.json();
      setTrail(data.updates ?? []);
      setIncidentStatus(data.incident_status ?? null);
      if (
        data.trigger_latitude != null &&
        data.trigger_longitude != null &&
        data.trigger_timestamp
      ) {
        setTriggerFallback({
          id: 'sos-trigger',
          latitude: data.trigger_latitude,
          longitude: data.trigger_longitude,
          sequence: 0,
          recorded_at: data.trigger_timestamp,
          accuracy_metres: data.trigger_accuracy_m ?? null,
        });
      }
      setLastUpdated(new Date());
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load location data.');
    } finally {
      setLoading(false);
    }
  }, [incidentId, shareToken]);

  const fetchSafety = useCallback(async () => {
    if (!incidentId || !shareToken) return;
    try {
      const res = await fetch(
        `${API_BASE}/incidents/${incidentId}/location/safety?share_token=${encodeURIComponent(shareToken)}`
      );
      if (res.ok) setSafety(await res.json());
    } catch {
      // Non-critical — safety score is supplementary
    }
  }, [incidentId, shareToken]);

  // Initial load + polling fallback
  useEffect(() => {
    if (!incidentId || !shareToken) {
      setError('Invalid tracking link. Please check the URL.');
      setLoading(false);
      return;
    }

    fetchTrail();
    fetchSafety();

    const pollInterval = setInterval(() => {
      fetchTrail();
      fetchSafety();
    }, POLL_INTERVAL_MS);

    return () => clearInterval(pollInterval);
  }, [fetchTrail, fetchSafety, incidentId, shareToken]);

  // SSE live feed
  useEffect(() => {
    if (!incidentId || !shareToken) return;

    const url = `${API_BASE}/incidents/${incidentId}/location/stream?share_token=${encodeURIComponent(shareToken)}&poll_interval_s=2`;
    const es = new EventSource(url);

    es.addEventListener('connected', () => setSseConnected(true));
    es.onmessage = (e) => {
      try {
        const ping: TrailPoint = JSON.parse(e.data);
        setTrail((prev) => {
          const exists = prev.some((p) => p.id === ping.id);
          if (exists) return prev;
          return [...prev, ping].sort((a, b) => a.sequence - b.sequence);
        });
        setLastUpdated(new Date());
      } catch {
        // malformed SSE data — ignore
      }
    };
    es.onerror = () => setSseConnected(false);

    eventSourceRef.current = es;
    return () => {
      es.close();
      setSseConnected(false);
    };
  }, [incidentId, shareToken]);

  // Derived state — show initial SOS trigger pin if live breadcrumb pings haven't arrived yet
  const effectiveTrail = trail.length > 0 ? trail : triggerFallback ? [triggerFallback] : [];
  const usingTriggerFallback = trail.length === 0 && triggerFallback != null;
  const latestPoint = effectiveTrail[effectiveTrail.length - 1] ?? null;
  const ageSeconds = latestPoint
    ? Math.max(0, Math.floor((nowMs - parseUtcDate(latestPoint.recorded_at).getTime()) / 1000))
    : null;
  const isStale = ageSeconds != null && ageSeconds > 120;
  const googleMapsUrl = latestPoint
    ? `https://www.google.com/maps?q=${latestPoint.latitude},${latestPoint.longitude}`
    : null;

  if (!incidentId || !shareToken) {
    return <ErrorState message="Invalid tracking link. Please check the URL." />;
  }

  if (loading) {
    return (
      <div className="min-h-screen bg-slate-900 flex items-center justify-center">
        <div className="text-center">
          <Loader2 className="w-10 h-10 text-rose-400 animate-spin mx-auto mb-3" />
          <p className="text-slate-400 text-sm">Loading live location…</p>
        </div>
      </div>
    );
  }

  if (error && effectiveTrail.length === 0) {
    return <ErrorState message={error} />;
  }

  return (
    <div className="min-h-screen bg-slate-900 text-white flex flex-col">
      {/* Header */}
      <div className="bg-rose-900/60 border-b border-rose-800/60 px-4 py-3">
        <div className="max-w-4xl mx-auto flex items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 rounded-lg bg-rose-500 flex items-center justify-center">
              <Shield className="w-4 h-4" />
            </div>
            <div>
              <p className="font-black text-sm">🆘 SafeHer — Live Tracking</p>
              <p className="text-rose-300 text-[11px]">Emergency location share — read only</p>
            </div>
          </div>
          <div className="flex items-center gap-2 text-xs">
            {sseConnected ? (
              <span className="flex items-center gap-1 text-emerald-400">
                <Wifi className="w-3.5 h-3.5" /> Live
              </span>
            ) : (
              <span className="flex items-center gap-1 text-amber-400">
                <WifiOff className="w-3.5 h-3.5" /> Polling
              </span>
            )}
          </div>
        </div>
      </div>

      {/* Stats bar */}
      <div className="bg-slate-800/80 border-b border-slate-700/40 px-4 py-2">
        <div className="max-w-4xl mx-auto flex flex-wrap gap-4 text-xs text-slate-400 items-center">
          <span className="flex items-center gap-1.5">
            <Navigation className="w-3.5 h-3.5 text-rose-400" />
            {trail.length} location pings
          </span>
          {safety?.avg_distance_to_safe_place_km != null && (
            <span className="flex items-center gap-1.5">
              <Shield className="w-3.5 h-3.5 text-blue-400" />
              Avg {safety.avg_distance_to_safe_place_km.toFixed(2)} km from safe place
            </span>
          )}
          {lastUpdated && (
            <span className="flex items-center gap-1.5 ml-auto">
              <RefreshCw className="w-3 h-3" />
              Updated {lastUpdated.toLocaleTimeString()}
            </span>
          )}
        </div>
      </div>

      {/* Stale / Trigger-Fallback / Transient Error Notice */}
      {incidentStatus && incidentStatus !== 'active' && (
        <div className="bg-emerald-950/70 border-b border-emerald-700/60 px-4 py-2 text-xs text-emerald-100">
          <div className="max-w-4xl mx-auto">
            Incident status: <strong className="uppercase">{incidentStatus}</strong> — showing recorded coordinates.
          </div>
        </div>
      )}
      {usingTriggerFallback && (
        <div className="bg-sky-950/70 border-b border-sky-700/60 px-4 py-2 text-xs text-sky-100">
          <div className="max-w-4xl mx-auto">
            Showing initial SOS trigger location while waiting for continuous live GPS updates.
          </div>
        </div>
      )}
      {isStale && latestPoint && (
        <div className="bg-amber-900/50 border-b border-amber-600/60 px-4 py-2 text-xs text-amber-100">
          <div className="max-w-4xl mx-auto flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 shrink-0 text-amber-300" />
            <span>
              <strong>Stale location:</strong> Last GPS update was recorded {ageSeconds}s ago
              ({parseUtcDate(latestPoint.recorded_at).toLocaleTimeString()}). This is NOT guaranteed to be live.
            </span>
          </div>
        </div>
      )}
      {error && effectiveTrail.length > 0 && (
        <div className="bg-rose-950/80 border-b border-rose-700 px-4 py-1.5 text-xs text-rose-200">
          <div className="max-w-4xl mx-auto">Connection issue ({error}) — showing last received coordinates.</div>
        </div>
      )}

      {/* Map */}
      <div className="flex-1 p-4">
        <div className="max-w-4xl mx-auto w-full" style={{ height: '65vh', minHeight: '480px' }}>
          {effectiveTrail.length > 0 ? (
            <LiveTrackingMap
              trail={effectiveTrail}
              safetyScore={safety?.safety_score ?? null}
              nearestSafePlaceName={safety?.nearest_safe_place_name ?? null}
              nearestSafePlaceId={safety?.nearest_safe_place_id ?? null}
            />
          ) : (
            <div className="w-full h-full bg-slate-800 rounded-2xl flex items-center justify-center border border-slate-700 p-6">
              <div className="text-center text-slate-400 max-w-sm space-y-2">
                <Navigation className="w-10 h-10 mx-auto mb-2 opacity-30" />
                <p className="text-sm font-semibold text-slate-200">Waiting for location data…</p>
                <p className="text-xs">
                  The sender&apos;s device must allow browser GPS permissions and keep the SafeHer SOS tab open to transmit coordinates.
                </p>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Action bar */}
      {latestPoint && (
        <div className="p-4 bg-slate-900 border-t border-slate-800">
          <div className="max-w-4xl mx-auto flex flex-col sm:flex-row gap-3">
            <a
              href={googleMapsUrl!}
              target="_blank"
              rel="noopener noreferrer"
              className="flex-1 py-3 bg-blue-600 hover:bg-blue-500 text-white font-bold rounded-xl text-sm text-center flex items-center justify-center gap-2 transition-colors"
            >
              <Navigation className="w-4 h-4" />
              Open in Google Maps
            </a>
            <a
              href="tel:112"
              className="flex-1 py-3 bg-rose-600 hover:bg-rose-500 text-white font-bold rounded-xl text-sm text-center flex items-center justify-center gap-2 transition-colors"
            >
              <Phone className="w-4 h-4 animate-bounce" />
              Call 112 Emergency
            </a>
          </div>
        </div>
      )}
    </div>
  );
};

const ErrorState: React.FC<{ message: string }> = ({ message }) => (
  <div className="min-h-screen bg-slate-900 flex items-center justify-center p-6">
    <div className="text-center max-w-sm">
      <AlertTriangle className="w-14 h-14 text-rose-400 mx-auto mb-4" />
      <h2 className="text-white font-black text-xl mb-2">Tracking Unavailable</h2>
      <p className="text-slate-400 text-sm mb-6">{message}</p>
      <a
        href="tel:112"
        className="inline-flex items-center gap-2 px-6 py-3 bg-rose-600 hover:bg-rose-500 text-white font-bold rounded-xl transition-colors"
      >
        <Phone className="w-4 h-4" /> Call 112 Emergency
      </a>
    </div>
  </div>
);
