import React, { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, CheckCircle2, Eye, Loader2, Shield, XCircle } from 'lucide-react';
import { useAuth } from '../../contexts/AuthContext';
import { API_BASE_URL as API_BASE } from '../../config/api';

interface ModerationReport {
  id: string;
  category: string;
  severity: string;
  title: string;
  description: string;
  latitude: number;
  longitude: number;
  is_location_fuzzed: boolean;
  is_anonymous: boolean;
  status: string;
  possible_duplicate_of_id: string | null;
  flag_count: number;
  created_at: string;
}

export const ModerationQueuePage: React.FC = () => {
  const { token, user } = useAuth();
  const [reports, setReports] = useState<ModerationReport[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reasonById, setReasonById] = useState<Record<string, string>>({});
  const [revealedInfo, setRevealedInfo] = useState<Record<string, string>>({});

  const isModerator = user?.role === 'admin' || user?.role === 'coordinator';

  const loadQueue = useCallback(async () => {
    if (!token || !isModerator) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/community/moderation/queue`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok) throw new Error(`Queue fetch failed (HTTP ${res.status})`);
      const data = await res.json();
      setReports(data.reports ?? []);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load moderation queue.');
    } finally {
      setLoading(false);
    }
  }, [token, isModerator]);

  useEffect(() => {
    loadQueue();
  }, [loadQueue]);

  const handleTransition = async (reportId: string, toStatus: string) => {
    const reason = (reasonById[reportId] || '').trim();
    if (reason.length < 5) {
      setError('Enter a moderation reason (at least 5 characters) before taking action.');
      return;
    }
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/community/moderation/${reportId}/transition`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ to_status: toStatus, reason }),
      });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(body.message || `Action failed (HTTP ${res.status})`);
      await loadQueue();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Transition failed.');
    }
  };

  const handleRevealReporter = async (reportId: string) => {
    const reason = (reasonById[reportId] || '').trim();
    if (reason.length < 5) {
      setError('Enter a documented audit reason (at least 5 characters) to reveal reporter identity.');
      return;
    }
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/community/moderation/${reportId}/reporter`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ reason }),
      });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(body.message || 'Reveal failed.');
      setRevealedInfo((prev) => ({
        ...prev,
        [reportId]: `${body.reporter_email ?? 'Deleted account'} (audit #${String(body.audit_action_id).slice(0, 8)})`,
      }));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Reveal failed.');
    }
  };

  if (!isModerator) {
    return (
      <div className="min-h-screen bg-slate-900 text-white flex items-center justify-center p-6">
        <div className="max-w-sm text-center space-y-2">
          <Shield className="w-12 h-12 mx-auto text-rose-400" />
          <h1 className="text-lg font-black">Moderator Access Required</h1>
          <p className="text-xs text-slate-400">
            This queue is restricted to authorized coordinators and platform administrators.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-900 text-white py-8 px-4">
      <div className="max-w-5xl mx-auto space-y-5">
        <div>
          <h1 className="text-2xl font-black tracking-tight">Moderation Queue</h1>
          <p className="text-xs text-slate-400 mt-1">
            Ordered by abuse flag count, severity, and age. Every transition and identity reveal is audit-logged.
          </p>
        </div>

        {error && (
          <div className="p-3 rounded-xl bg-rose-900/40 border border-rose-700 text-rose-200 text-xs flex gap-2">
            <AlertTriangle className="w-4 h-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {loading ? (
          <div className="py-16 flex justify-center">
            <Loader2 className="w-8 h-8 animate-spin text-rose-400" />
          </div>
        ) : reports.length === 0 ? (
          <div className="py-16 text-center bg-slate-800/40 border border-slate-700 rounded-2xl text-slate-400 text-sm">
            Moderation queue is clear.
          </div>
        ) : (
          <div className="space-y-4">
            {reports.map((report) => (
              <div
                key={report.id}
                className="bg-slate-800/70 border border-slate-700 rounded-2xl p-5 space-y-3 text-xs"
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <h2 className="font-bold text-sm text-white">{report.title}</h2>
                    <p className="text-slate-400 mt-0.5">
                      {report.category.replace(/_/g, ' ')} · Severity: {report.severity} · Exact coords: {report.latitude.toFixed(4)}, {report.longitude.toFixed(4)}
                    </p>
                  </div>
                  <div className="flex gap-2">
                    {report.flag_count > 0 && (
                      <span className="px-2 py-0.5 rounded-full bg-rose-500/20 text-rose-300 font-bold">
                        {report.flag_count} flag(s)
                      </span>
                    )}
                    {report.possible_duplicate_of_id && (
                      <span className="px-2 py-0.5 rounded-full bg-amber-500/20 text-amber-300 font-bold">
                        Possible duplicate
                      </span>
                    )}
                    <span className="px-2 py-0.5 rounded-full bg-blue-500/20 text-blue-300 font-bold uppercase">
                      {report.status}
                    </span>
                  </div>
                </div>

                <p className="text-slate-300">{report.description}</p>

                <input
                  value={reasonById[report.id] || ''}
                  onChange={(e) =>
                    setReasonById((prev) => ({ ...prev, [report.id]: e.target.value }))
                  }
                  placeholder="Required audit reason (min 5 chars)..."
                  className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-white"
                />

                {revealedInfo[report.id] && (
                  <div className="p-2 rounded-lg bg-amber-500/10 border border-amber-500/30 text-amber-200">
                    Reporter (audit-logged): {revealedInfo[report.id]}
                  </div>
                )}

                <div className="flex flex-wrap gap-2">
                  {report.status === 'submitted' && (
                    <button
                      type="button"
                      onClick={() => handleTransition(report.id, 'under_review')}
                      className="px-3 py-1.5 rounded-lg bg-slate-700 hover:bg-slate-600 font-semibold cursor-pointer"
                    >
                      Start Review
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => handleTransition(report.id, 'verified')}
                    className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 font-semibold inline-flex items-center gap-1 cursor-pointer"
                  >
                    <CheckCircle2 className="w-3.5 h-3.5" /> Verify
                  </button>
                  <button
                    type="button"
                    onClick={() => handleTransition(report.id, 'rejected')}
                    className="px-3 py-1.5 rounded-lg bg-rose-600 hover:bg-rose-500 font-semibold inline-flex items-center gap-1 cursor-pointer"
                  >
                    <XCircle className="w-3.5 h-3.5" /> Reject
                  </button>
                  <button
                    type="button"
                    onClick={() => handleRevealReporter(report.id)}
                    className="ml-auto px-3 py-1.5 rounded-lg bg-amber-500/20 hover:bg-amber-500/30 text-amber-200 font-semibold inline-flex items-center gap-1 cursor-pointer"
                  >
                    <Eye className="w-3.5 h-3.5" /> Reveal Reporter (Audited)
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
