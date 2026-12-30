import React, { useEffect, useState } from 'react';
import { Copy, ExternalLink, MapPin, PhoneCall, ShieldAlert } from 'lucide-react';
import { API_BASE_URL, sanitizeTelHref } from '../../config/api';

interface NearbyStation {
  id: string;
  name: string;
  category: string;
  address: string | null;
  phone_number: string | null;
  latitude: number;
  longitude: number;
  distance_km?: number | null;
  is_24_7: boolean;
  source?: string | null;
  last_verified_at?: string | null;
}

interface PoliceHandoffCardProps {
  latitude: number | null | undefined;
  longitude: number | null | undefined;
  accuracyMeters: number | null | undefined;
  trackingUrl: string | null;
  locationTimestamp?: string | null;
}

export const PoliceHandoffCard: React.FC<PoliceHandoffCardProps> = ({
  latitude,
  longitude,
  accuracyMeters,
  trackingUrl,
  locationTimestamp,
}) => {
  const [stations, setStations] = useState<NearbyStation[]>([]);
  const [loading, setLoading] = useState(false);
  const [copied, setCopied] = useState(false);
  const [fetchError, setFetchError] = useState<string | null>(null);

  useEffect(() => {
    if (latitude == null || longitude == null) return;
    let cancelled = false;

    const loadStations = async () => {
      setLoading(true);
      setFetchError(null);
      try {
        const res = await fetch(
          `${API_BASE_URL}/places/nearby?latitude=${latitude}&longitude=${longitude}&radius_km=15&category=police_station&verified_only=true&limit=2`
        );
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data = await res.json();
        let list: NearbyStation[] = Array.isArray(data.places) ? data.places : [];

        // If no police station in verified dataset within 15 km, check unverified / OpenStreetMap fallback
        if (list.length === 0) {
          const osmRes = await fetch(
            `${API_BASE_URL}/places/nearby?latitude=${latitude}&longitude=${longitude}&radius_km=15&category=police_station&verified_only=false&limit=2`
          );
          if (osmRes.ok) {
            const osmData = await osmRes.json();
            list = Array.isArray(osmData.places) ? osmData.places : [];
          }
        }
        if (list.length === 0) {
          const hdRes = await fetch(
            `${API_BASE_URL}/places/nearby?latitude=${latitude}&longitude=${longitude}&radius_km=15&category=women_helpdesk&verified_only=true&limit=2`
          );
          if (hdRes.ok) {
            const hdData = await hdRes.json();
            list = Array.isArray(hdData.places) ? hdData.places : [];
          }
        }
        if (!cancelled) setStations(list);
      } catch {
        if (!cancelled) setFetchError('Could not load nearby stations right now. Call 112 directly.');
      } finally {
        if (!cancelled) setLoading(false);
      }
    };

    void loadStations();
    return () => {
      cancelled = true;
    };
  }, [latitude, longitude]);

  const handleCopySummary = async () => {
    const coordStr =
      latitude != null && longitude != null
        ? `${latitude.toFixed(5)}, ${longitude.toFixed(5)}${accuracyMeters != null ? ` (±${Math.round(accuracyMeters)}m)` : ''}`
        : 'Location unavailable';
    const timeStr = locationTimestamp || new Date().toISOString();
    const nearest = stations[0];
    const summaryLines = [
      'SAFEHER EMERGENCY HANDOFF (For 112 / Police / HQ)',
      `Last recorded location: ${coordStr}`,
      `Recorded at: ${timeStr}`,
      latitude != null && longitude != null
        ? `Map: https://www.google.com/maps/search/?api=1&query=${latitude},${longitude}`
        : null,
      trackingUrl ? `Live tracking link: ${trackingUrl}` : null,
      nearest
        ? `Nearest verified facility: ${nearest.name}${nearest.distance_km != null ? ` (${nearest.distance_km.toFixed(2)} km)` : ''}`
        : null,
      'Note: Sent by user/contact — SafeHer does not auto-dispatch police.',
    ].filter(Boolean);

    try {
      await navigator.clipboard.writeText(summaryLines.join('\n'));
      setCopied(true);
      setTimeout(() => setCopied(false), 2500);
    } catch {
      // Clipboard blocked in restricted contexts
    }
  };

  return (
    <div className="bg-slate-900 text-white rounded-xl p-4 space-y-3 border border-slate-700">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <ShieldAlert className="w-4 h-4 text-amber-400 shrink-0" />
          <h4 className="text-xs font-bold uppercase tracking-wider">
            Police / 112 Handoff
          </h4>
        </div>
        <a
          href="tel:112"
          className="px-3 py-1.5 rounded-lg bg-emergency-red hover:bg-emergency-red-dark text-white text-xs font-bold inline-flex items-center gap-1.5"
        >
          <PhoneCall className="w-3.5 h-3.5" />
          <span>Call 112 (Primary)</span>
        </a>
      </div>

      <p className="text-[11px] text-slate-300 leading-relaxed">
        SafeHer does <strong>NOT</strong> automatically notify or dispatch police/112. Contact responders directly using <strong>112</strong> or a verified station below and share the emergency summary.
      </p>

      {loading ? (
        <p className="text-[11px] text-slate-400">Looking up nearest verified police stations...</p>
      ) : fetchError ? (
        <p className="text-[11px] text-amber-300">{fetchError}</p>
      ) : stations.length === 0 ? (
        <p className="text-[11px] text-slate-400">
          No verified police station found within 15 km in the current dataset. Call <strong>112</strong> directly.
        </p>
      ) : (
        <div className="space-y-2">
          {stations.map((st) => {
            const safeTel = sanitizeTelHref(st.phone_number);
            return (
              <div
                key={st.id}
                className="bg-slate-800/90 border border-slate-700 rounded-lg p-3 flex flex-wrap items-center justify-between gap-2 text-xs"
              >
                <div className="min-w-0">
                  <div className="font-bold text-white flex flex-wrap items-center gap-1.5">
                    <span>{st.name}</span>
                    {st.is_24_7 && (
                      <span className="text-[10px] px-1.5 py-0.5 rounded bg-emerald-900/70 text-emerald-300 border border-emerald-700 font-semibold">
                        24/7
                      </span>
                    )}
                  </div>
                  <div className="text-[11px] text-slate-400 flex items-center gap-1 mt-0.5">
                    <MapPin className="w-3 h-3 shrink-0" />
                    <span>
                      {st.distance_km != null ? `${st.distance_km.toFixed(2)} km away` : 'Verified facility'}
                      {st.source ? ` • Source: ${st.source}` : ''}
                    </span>
                  </div>
                </div>
                <div className="flex items-center gap-1.5">
                  {safeTel && (
                    <a
                      href={`tel:${safeTel}`}
                      className="px-2.5 py-1.5 rounded-lg bg-emerald-700 hover:bg-emerald-600 text-white font-semibold inline-flex items-center gap-1 text-[11px]"
                    >
                      <PhoneCall className="w-3 h-3" />
                      <span>Call</span>
                    </a>
                  )}
                  <a
                    href={`https://www.google.com/maps/dir/?api=1&destination=${st.latitude},${st.longitude}`}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="px-2.5 py-1.5 rounded-lg bg-slate-700 hover:bg-slate-600 text-white font-semibold inline-flex items-center gap-1 text-[11px]"
                  >
                    <ExternalLink className="w-3 h-3" />
                    <span>Directions</span>
                  </a>
                </div>
              </div>
            );
          })}
        </div>
      )}

      <button
        type="button"
        onClick={handleCopySummary}
        className="w-full py-2 px-3 rounded-lg bg-white/10 hover:bg-white/20 border border-slate-600 text-xs font-semibold text-white inline-flex items-center justify-center gap-1.5 cursor-pointer"
      >
        <Copy className="w-3.5 h-3.5" />
        <span>{copied ? 'Emergency Summary Copied!' : 'Copy Emergency Summary for 112 / Police'}</span>
      </button>
    </div>
  );
};
