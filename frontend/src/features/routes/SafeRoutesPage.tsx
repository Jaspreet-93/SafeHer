import React, { useEffect, useRef, useState } from 'react';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import { AlertTriangle, Compass, Info, MapPin, Navigation, Shield } from 'lucide-react';
import { API_BASE_URL, escapeHtml } from '../../config/api';
import { useAuth } from '../../contexts/AuthContext';
import { useGeolocation } from '../../hooks/useGeolocation';

interface Facility {
  id: string;
  name: string;
  category: string;
  latitude: number;
  longitude: number;
  distance_m: number;
  is_24_7: boolean;
}

interface RouteOption {
  route_id: string;
  label: string;
  distance_km: number;
  duration_minutes: number | null;
  geometry: [number, number][];
  source: string;
  is_mock_geometry: boolean;
  verified_safe_places_count: number;
  facility_counts_by_category: Record<string, number>;
  verified_community_reports_count: number;
  nearby_facilities: Facility[];
}

interface AnalyzeResponse {
  corridor_radius_m: number;
  is_mock_geometry: boolean;
  evidence_notice: string;
  routes: RouteOption[];
}

interface SafeRoutesPageProps {
  onMonitorInGuardian: () => void;
}

const ROUTE_COLORS = ['#0284c7', '#7c3aed', '#0d9488'];

export const SafeRoutesPage: React.FC<SafeRoutesPageProps> = ({ onMonitorInGuardian }) => {
  const { token, isAuthenticated } = useAuth();
  const geo = useGeolocation();
  const [originLat, setOriginLat] = useState('28.6139');
  const [originLng, setOriginLng] = useState('77.2090');
  const [destLat, setDestLat] = useState('28.6315');
  const [destLng, setDestLng] = useState('77.2167');
  const [radiusM, setRadiusM] = useState(500);
  const [data, setData] = useState<AnalyzeResponse | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const mapRef = useRef<HTMLDivElement | null>(null);
  const mapInstanceRef = useRef<L.Map | null>(null);
  const layerGroupRef = useRef<L.LayerGroup | null>(null);

  useEffect(() => {
    if (!mapRef.current || mapInstanceRef.current) return;
    const map = L.map(mapRef.current).setView([28.622, 77.213], 13);
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '&copy; OpenStreetMap contributors',
    }).addTo(map);
    layerGroupRef.current = L.layerGroup().addTo(map);
    mapInstanceRef.current = map;
    return () => {
      map.remove();
      mapInstanceRef.current = null;
    };
  }, []);

  useEffect(() => {
    if (!data || !layerGroupRef.current || !mapInstanceRef.current) return;
    const group = layerGroupRef.current;
    group.clearLayers();
    const bounds: [number, number][] = [];

    data.routes.forEach((route, idx) => {
      const isSelected = route.route_id === selectedId;
      const color = ROUTE_COLORS[idx % ROUTE_COLORS.length];
      L.polyline(route.geometry, {
        color,
        weight: isSelected ? 6 : 3,
        opacity: isSelected ? 0.95 : 0.45,
        dashArray: route.is_mock_geometry ? '8 6' : undefined,
      })
        .bindPopup(
          `<strong>${escapeHtml(route.label)}</strong><br/>${route.distance_km} km • ${route.verified_safe_places_count} verified facilities`
        )
        .addTo(group);
      route.geometry.forEach((p) => bounds.push(p));
    });

    const active = data.routes.find((r) => r.route_id === selectedId) || data.routes[0];
    if (active) {
      active.nearby_facilities.forEach((f) => {
        L.circleMarker([f.latitude, f.longitude], {
          radius: 7,
          color: '#059669',
          fillColor: '#10b981',
          fillOpacity: 0.85,
        })
          .bindPopup(
            `<strong>${escapeHtml(f.name)}</strong><br/>${escapeHtml(f.category.replace(/_/g, ' '))} • ${f.distance_m} m`
          )
          .addTo(group);
      });
    }

    if (bounds.length > 0) {
      mapInstanceRef.current.fitBounds(bounds, { padding: [24, 24] });
    }
  }, [data, selectedId]);

  const useMyLocation = () => {
    if (geo.latitude != null && geo.longitude != null) {
      setOriginLat(geo.latitude.toFixed(6));
      setOriginLng(geo.longitude.toFixed(6));
    }
  };

  const handleAnalyze = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token) {
      setError('Please sign in to analyze route corridors.');
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE_URL}/routes/analyze`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
        body: JSON.stringify({
          origin_lat: Number(originLat),
          origin_lng: Number(originLng),
          dest_lat: Number(destLat),
          dest_lng: Number(destLng),
          corridor_radius_m: radiusM,
        }),
      });
      const body = await res.json();
      if (!res.ok) throw new Error(body.detail || `HTTP ${res.status}`);
      setData(body);
      setSelectedId(body.routes?.[0]?.route_id ?? null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to analyze routes.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="max-w-6xl mx-auto w-full px-4 sm:px-6 py-6 space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-900 flex items-center gap-2">
            <Compass className="w-5 h-5 text-sky-600" /> Route Intelligence (Evidence-Based)
          </h1>
          <p className="text-xs text-slate-500 mt-0.5">
            Compare candidate corridors by verified emergency facility coverage and fuzzed verified reports.
          </p>
        </div>
        <button
          type="button"
          onClick={onMonitorInGuardian}
          className="px-3 py-2 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold inline-flex items-center gap-1.5 cursor-pointer"
        >
          <Shield className="w-4 h-4" /> Monitor this Trip in Guardian
        </button>
      </div>

      <div className="p-3 rounded-xl bg-amber-50 border border-amber-200 text-amber-900 text-xs flex items-start gap-2">
        <Info className="w-4 h-4 shrink-0 mt-0.5" />
        <span>
          SafeHer never labels a route as &ldquo;safe&rdquo; or &ldquo;dangerous&rdquo; without continuous real-time evidence. Counts reflect stored verified facilities and fuzzed verified community reports only.
        </span>
      </div>

      <form
        onSubmit={handleAnalyze}
        className="bg-white border border-slate-200 rounded-2xl p-4 grid grid-cols-2 md:grid-cols-6 gap-3 items-end text-xs"
      >
        <div>
          <label className="block font-semibold text-slate-600 mb-1">Origin Lat</label>
          <input value={originLat} onChange={(e) => setOriginLat(e.target.value)} className="w-full px-2.5 py-2 border border-slate-200 rounded-lg" />
        </div>
        <div>
          <label className="block font-semibold text-slate-600 mb-1">Origin Lng</label>
          <input value={originLng} onChange={(e) => setOriginLng(e.target.value)} className="w-full px-2.5 py-2 border border-slate-200 rounded-lg" />
        </div>
        <div>
          <label className="block font-semibold text-slate-600 mb-1">Dest Lat</label>
          <input value={destLat} onChange={(e) => setDestLat(e.target.value)} className="w-full px-2.5 py-2 border border-slate-200 rounded-lg" />
        </div>
        <div>
          <label className="block font-semibold text-slate-600 mb-1">Dest Lng</label>
          <input value={destLng} onChange={(e) => setDestLng(e.target.value)} className="w-full px-2.5 py-2 border border-slate-200 rounded-lg" />
        </div>
        <div>
          <label className="block font-semibold text-slate-600 mb-1">Corridor (m)</label>
          <select
            value={radiusM}
            onChange={(e) => setRadiusM(Number(e.target.value))}
            className="w-full px-2.5 py-2 border border-slate-200 rounded-lg bg-white"
          >
            <option value={250}>250 m</option>
            <option value={500}>500 m</option>
            <option value={1000}>1000 m</option>
          </select>
        </div>
        <div className="flex gap-2">
          <button
            type="button"
            disabled={geo.latitude == null}
            onClick={useMyLocation}
            title="Use current GPS"
            className="px-2.5 py-2 rounded-lg border border-slate-200 hover:bg-slate-50 disabled:opacity-40 cursor-pointer"
          >
            <Navigation className="w-4 h-4" />
          </button>
          <button
            type="submit"
            disabled={busy || !isAuthenticated}
            className="flex-1 py-2 px-3 rounded-lg bg-sky-600 hover:bg-sky-700 text-white font-semibold disabled:opacity-50 cursor-pointer"
          >
            {busy ? 'Analyzing...' : 'Compare'}
          </button>
        </div>
      </form>

      {error && (
        <div className="p-3 rounded-xl bg-red-50 border border-red-200 text-red-700 text-xs flex items-center gap-2">
          <AlertTriangle className="w-4 h-4" /> {error}
        </div>
      )}

      {data?.is_mock_geometry && (
        <div className="p-2.5 rounded-lg bg-slate-100 border border-slate-300 text-slate-700 text-[11px] font-semibold">
          [MOCK GEOMETRY] Showing corridor approximations (dashed lines) — configure OSRM_BASE_URL for turn-by-turn road alternatives.
        </div>
      )}

      <div className="grid lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2 bg-white border border-slate-200 rounded-2xl overflow-hidden shadow-sm">
          <div ref={mapRef} className="w-full h-[380px]" />
        </div>

        <div className="space-y-3">
          {!data ? (
            <div className="bg-white border border-slate-200 rounded-2xl p-5 text-xs text-slate-500 flex items-center gap-2">
              <MapPin className="w-4 h-4 text-slate-400" />
              Click <strong>Compare</strong> to inspect nearby verified emergency facilities along alternate corridors.
            </div>
          ) : (
            data.routes.map((route, idx) => (
              <button
                key={route.route_id}
                type="button"
                onClick={() => setSelectedId(route.route_id)}
                className={`w-full text-left p-4 rounded-2xl border transition-all cursor-pointer ${
                  route.route_id === selectedId
                    ? 'bg-sky-50 border-sky-400 shadow-sm'
                    : 'bg-white border-slate-200 hover:border-slate-300'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-bold text-sm text-slate-900 flex items-center gap-2">
                    <span
                      className="w-2.5 h-2.5 rounded-full inline-block"
                      style={{ backgroundColor: ROUTE_COLORS[idx % ROUTE_COLORS.length] }}
                    />
                    {route.label}
                  </span>
                  <span className="text-xs font-semibold text-slate-600">
                    {route.distance_km} km
                  </span>
                </div>
                <div className="mt-2 grid grid-cols-2 gap-2 text-[11px]">
                  <div className="p-2 rounded-lg bg-emerald-50 text-emerald-800">
                    <div className="font-bold text-sm">{route.verified_safe_places_count}</div>
                    <div>Verified facilities ≤{data.corridor_radius_m}m</div>
                  </div>
                  <div className="p-2 rounded-lg bg-slate-100 text-slate-700">
                    <div className="font-bold text-sm">{route.verified_community_reports_count}</div>
                    <div>Verified reports (fuzzed)</div>
                  </div>
                </div>
              </button>
            ))
          )}
        </div>
      </div>
    </div>
  );
};
