import React, { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle,
  Flag,
  Loader2,
  MapPin,
  PlusCircle,
  ShieldAlert,
  ShieldCheck,
} from 'lucide-react';
import { useAuth } from '../../contexts/AuthContext';
import { useGeolocation } from '../../hooks/useGeolocation';
import { ReportModal } from './ReportModal';
import { API_BASE_URL as API_BASE } from '../../config/api';

interface PublicReport {
  id: string;
  category: string;
  severity: 'low' | 'medium' | 'high';
  title: string;
  description: string;
  latitude: number;
  longitude: number;
  is_location_fuzzed: boolean;
  status: string;
  source_label: string;
  distance_km: number | null;
  created_at: string;
}

const CATEGORY_OPTIONS = [
  { key: '', label: 'All' },
  { key: 'street_lighting', label: 'Street Lighting' },
  { key: 'damaged_infrastructure', label: 'Infrastructure' },
  { key: 'unsafe_public_spaces', label: 'Unsafe Spaces' },
  { key: 'harassment', label: 'Harassment' },
  { key: 'transport_safety', label: 'Transport' },
  { key: 'other', label: 'Other' },
];

export const CommunityPage: React.FC = () => {
  const { token, isAuthenticated } = useAuth();
  const geo = useGeolocation(false);

  const [reports, setReports] = useState<PublicReport[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [category, setCategory] = useState('');
  const [radiusKm, setRadiusKm] = useState(10);
  const [modalOpen, setModalOpen] = useState(false);
  const [flagNotice, setFlagNotice] = useState<string | null>(null);

  const userLat = geo.latitude ?? 28.6139;
  const userLng = geo.longitude ?? 77.2090;

  const fetchReports = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const params = new URLSearchParams({
        latitude: String(userLat),
        longitude: String(userLng),
        radius_km: String(radiusKm),
        limit: '50',
      });
      if (category) params.set('category', category);

      const res = await fetch(`${API_BASE}/community/reports?${params}`);
      if (!res.ok) throw new Error(`Failed to load community reports (HTTP ${res.status})`);
      const data = await res.json();
      setReports(data.reports ?? []);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to fetch community reports.');
    } finally {
      setLoading(false);
    }
  }, [userLat, userLng, radiusKm, category]);

  useEffect(() => {
    if (!geo.loading) fetchReports();
  }, [fetchReports, geo.loading]);

  const handleFlag = async (reportId: string) => {
    if (!isAuthenticated || !token) {
      setFlagNotice('Sign in to flag abusive or inaccurate reports.');
      return;
    }
    try {
      const res = await fetch(`${API_BASE}/community/reports/${reportId}/flag`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ reason: 'Flagged by community member for moderator review' }),
      });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(body.message || 'Could not flag report.');
      setFlagNotice('Thank you — report flagged for moderator review.');
    } catch (err) {
      setFlagNotice(err instanceof Error ? err.message : 'Flagging failed.');
    }
  };

  return (
    <div className="min-h-screen bg-slate-900 text-white py-8 px-4">
      <div className="max-w-5xl mx-auto space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-black tracking-tight flex items-center gap-2">
              <ShieldAlert className="w-6 h-6 text-amber-400" />
              Community Safety Network
            </h1>
            <p className="text-xs text-slate-400 mt-1">
              Verified &amp; resolved user-submitted reports. Reporter identities are never public; sensitive locations are fuzzed.
            </p>
          </div>
          <button
            type="button"
            onClick={() => setModalOpen(true)}
            className="px-4 py-2.5 rounded-xl bg-rose-600 hover:bg-rose-500 text-white text-xs font-bold flex items-center gap-2 cursor-pointer"
          >
            <PlusCircle className="w-4 h-4" />
            <span>Submit Report</span>
          </button>
        </div>

        {/* Filter bar */}
        <div className="bg-slate-800/70 border border-slate-700 rounded-2xl p-4 space-y-3">
          <div className="flex flex-wrap gap-2">
            {CATEGORY_OPTIONS.map((opt) => (
              <button
                key={opt.key || 'all'}
                type="button"
                onClick={() => setCategory(opt.key)}
                className={`px-3 py-1.5 rounded-full text-xs font-semibold cursor-pointer transition-colors ${
                  category === opt.key
                    ? 'bg-rose-500 text-white'
                    : 'bg-slate-700 text-slate-300 hover:bg-slate-600'
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>

          <div className="flex items-center gap-2 text-xs text-slate-300">
            <span>Radius:</span>
            {[2, 5, 10, 25].map((r) => (
              <button
                key={r}
                type="button"
                onClick={() => setRadiusKm(r)}
                className={`px-2.5 py-1 rounded-lg font-semibold cursor-pointer ${
                  radiusKm === r
                    ? 'bg-amber-500 text-slate-950'
                    : 'bg-slate-700 text-slate-300 hover:bg-slate-600'
                }`}
              >
                {r} km
              </button>
            ))}
          </div>
        </div>

        {flagNotice && (
          <div className="p-3 rounded-xl bg-slate-800 border border-slate-600 text-xs text-slate-200 flex items-center justify-between">
            <span>{flagNotice}</span>
            <button
              type="button"
              onClick={() => setFlagNotice(null)}
              className="text-slate-400 hover:text-white cursor-pointer"
            >
              Dismiss
            </button>
          </div>
        )}

        {error && (
          <div className="p-4 rounded-xl bg-rose-900/40 border border-rose-700 text-rose-200 text-xs flex gap-2">
            <AlertTriangle className="w-4 h-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {loading ? (
          <div className="py-16 flex items-center justify-center">
            <Loader2 className="w-8 h-8 animate-spin text-rose-400" />
          </div>
        ) : reports.length === 0 ? (
          <div className="py-16 text-center bg-slate-800/40 border border-slate-700/60 rounded-2xl text-slate-400 text-sm">
            <MapPin className="w-10 h-10 mx-auto mb-2 opacity-30" />
            <p>No verified community reports within {radiusKm} km.</p>
            <p className="text-xs mt-1">New submissions appear after moderator verification.</p>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {reports.map((report) => (
              <article
                key={report.id}
                className="bg-slate-800/70 border border-slate-700 rounded-2xl p-4 space-y-2.5"
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h2 className="font-bold text-sm text-white">{report.title}</h2>
                    <p className="text-[11px] text-amber-300 mt-0.5">{report.source_label}</p>
                  </div>
                  <span
                    className={`px-2 py-0.5 rounded-full text-[10px] font-bold uppercase ${
                      report.status === 'resolved'
                        ? 'bg-emerald-500/20 text-emerald-300'
                        : 'bg-blue-500/20 text-blue-300'
                    }`}
                  >
                    {report.status}
                  </span>
                </div>

                <p className="text-xs text-slate-300">{report.description}</p>

                <div className="flex flex-wrap items-center gap-2 text-[11px] text-slate-400 pt-1">
                  <span className="px-2 py-0.5 rounded bg-slate-700 text-slate-200">
                    {report.category.replace(/_/g, ' ')}
                  </span>
                  <span className="capitalize">Severity: {report.severity}</span>
                  {report.distance_km != null && <span>{report.distance_km.toFixed(2)} km away</span>}
                  {report.is_location_fuzzed && (
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-purple-500/20 text-purple-300">
                      <ShieldCheck className="w-3 h-3" /> Approximate area (privacy)
                    </span>
                  )}
                </div>

                <div className="flex items-center justify-between pt-2 border-t border-slate-700/60 text-[11px]">
                  <span className="text-slate-500">
                    {new Date(report.created_at).toLocaleDateString()}
                  </span>
                  <button
                    type="button"
                    onClick={() => handleFlag(report.id)}
                    className="inline-flex items-center gap-1 text-slate-400 hover:text-rose-300 cursor-pointer"
                  >
                    <Flag className="w-3.5 h-3.5" />
                    Flag issue
                  </button>
                </div>
              </article>
            ))}
          </div>
        )}
      </div>

      <ReportModal
        isOpen={modalOpen}
        onClose={() => setModalOpen(false)}
        defaultLat={userLat}
        defaultLng={userLng}
        onSubmitted={fetchReports}
      />
    </div>
  );
};
