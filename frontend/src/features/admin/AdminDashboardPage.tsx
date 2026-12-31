import React, { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, CheckCircle2, Loader2, MessageCircle, Shield } from 'lucide-react';
import { API_BASE_URL } from '../../config/api';
import { useAuth } from '../../contexts/AuthContext';
import { EmailMonitoringPanel } from './EmailMonitoringPanel';
import { SafetyAnalyticsPanel } from './SafetyAnalyticsPanel';

interface OrgRow {
  id: string;
  name: string;
  slug: string;
  org_type: string;
  is_verified: boolean;
}

interface Overview {
  total_users: number;
  total_organizations: number;
  verified_organizations: number;
  total_incidents: number;
  pending_moderation_reports: number;
  notification_status_counts: Record<string, number>;
  organizations: OrgRow[];
}

interface AuditEntry {
  id: string;
  action: string;
  target_type: string;
  reason: string | null;
  created_at: string;
}

export const AdminDashboardPage: React.FC = () => {
  const { token, user } = useAuth();
  const [overview, setOverview] = useState<Overview | null>(null);
  const [logs, setLogs] = useState<AuditEntry[]>([]);
  const [integrations, setIntegrations] = useState<Record<string, string> | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const isAdmin = user?.role === 'admin';

  const loadAll = useCallback(async () => {
    if (!token || !isAdmin) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const [ovRes, logRes, healthRes] = await Promise.all([
        fetch(`${API_BASE_URL}/admin/overview`, { headers: { Authorization: `Bearer ${token}` } }),
        fetch(`${API_BASE_URL}/admin/audit-logs`, { headers: { Authorization: `Bearer ${token}` } }),
        fetch(`${API_BASE_URL}/health`),
      ]);
      if (!ovRes.ok) throw new Error(`HTTP ${ovRes.status}`);
      setOverview(await ovRes.json());
      if (logRes.ok) setLogs(await logRes.json());
      if (healthRes.ok) {
        const h = await healthRes.json();
        setIntegrations(h.integrations ?? null);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load admin overview.');
    } finally {
      setLoading(false);
    }
  }, [token, isAdmin]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const verifyOrg = async (orgId: string) => {
    if (!token) return;
    await fetch(`${API_BASE_URL}/admin/orgs/${orgId}/verify`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
      body: JSON.stringify({ reason: 'Verified via platform admin dashboard' }),
    });
    await loadAll();
  };

  if (!isAdmin) {
    return (
      <div className="min-h-screen bg-slate-900 text-white flex items-center justify-center p-6">
        <div className="text-center space-y-2 max-w-sm">
          <Shield className="w-12 h-12 mx-auto text-rose-400" />
          <h1 className="text-lg font-black">Admin Access Required</h1>
          <p className="text-xs text-slate-400">Restricted to platform administrators.</p>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-900 text-white py-8 px-4">
      <div className="max-w-5xl mx-auto space-y-5 text-xs">
        <h1 className="text-2xl font-black flex items-center gap-2">
          <Shield className="w-6 h-6 text-indigo-400" /> Platform Admin Dashboard
        </h1>

        {integrations && (
          <div className="p-4 rounded-2xl bg-slate-800/80 border border-slate-700 space-y-2">
            <div className="font-bold text-white flex items-center gap-2 text-xs">
              <MessageCircle className="w-4 h-4 text-emerald-400" />
              <span>Messaging &amp; Integration Channels</span>
            </div>
            <div className="flex flex-wrap gap-2 text-[11px]">
              {Object.entries(integrations).map(([k, v]) => {
                const isLive = v !== '[MOCK]';
                return (
                  <span
                    key={k}
                    className={`px-2.5 py-1 rounded-full border font-semibold ${
                      isLive
                        ? 'bg-emerald-950/70 border-emerald-600 text-emerald-200'
                        : 'bg-amber-950/50 border-amber-700 text-amber-200'
                    }`}
                  >
                    {k.toUpperCase()}: {v}
                  </span>
                );
              })}
            </div>
            <p className="text-[11px] text-slate-400">
              One-tap WhatsApp sharing (<code className="text-emerald-300">wa.me</code>) is active inside SOS &amp; Trip Guardian. Automated Meta WhatsApp Cloud API requires <code className="text-slate-200">WHATSAPP_PROVIDER=meta_cloud</code> + credentials in <code className="text-slate-200">backend/.env</code> (see <code className="text-slate-200">docs/WHATSAPP_SETUP.md</code>).
            </p>
          </div>
        )}

        {error && (
          <div className="p-3 rounded-xl bg-rose-900/40 border border-rose-700 text-rose-200 flex gap-2">
            <AlertTriangle className="w-4 h-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {loading || !overview ? (
          <div className="py-12 flex justify-center"><Loader2 className="w-7 h-7 animate-spin text-indigo-400" /></div>
        ) : (
          <>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              {[
                ['Users', overview.total_users],
                ['Organizations', overview.total_organizations],
                ['SOS Incidents', overview.total_incidents],
                ['Moderation Backlog', overview.pending_moderation_reports],
              ].map(([label, val]) => (
                <div key={String(label)} className="bg-slate-800/70 border border-slate-700 rounded-2xl p-4 text-center">
                  <div className="text-2xl font-black">{val}</div>
                  <div className="text-slate-400 mt-0.5">{label}</div>
                </div>
              ))}
            </div>

            <div className="bg-slate-800/70 border border-slate-700 rounded-2xl p-4 space-y-2">
              <h2 className="text-sm font-bold">Organizations Verification</h2>
              {overview.organizations.map((org) => (
                <div key={org.id} className="flex items-center justify-between bg-slate-900/60 px-3 py-2 rounded-lg">
                  <span>{org.name} ({org.org_type})</span>
                  {org.is_verified ? (
                    <span className="inline-flex items-center gap-1 text-emerald-300 font-bold">
                      <CheckCircle2 className="w-3.5 h-3.5" /> Verified
                    </span>
                  ) : (
                    <button
                      type="button"
                      onClick={() => verifyOrg(org.id)}
                      className="px-3 py-1 rounded-lg bg-emerald-600 hover:bg-emerald-500 font-bold cursor-pointer"
                    >
                      Verify
                    </button>
                  )}
                </div>
              ))}
            </div>

            <EmailMonitoringPanel />
            <SafetyAnalyticsPanel />

            <div className="bg-slate-800/70 border border-slate-700 rounded-2xl p-4 space-y-2">
              <h2 className="text-sm font-bold">Append-Only Audit Logs</h2>
              {logs.length === 0 ? (
                <p className="text-slate-400">No audit entries yet.</p>
              ) : (
                logs.map((a) => (
                  <div key={a.id} className="bg-slate-900/60 px-3 py-2 rounded-lg text-[11px] flex justify-between gap-2">
                    <span><strong>{a.action}</strong> ({a.target_type}) — {a.reason}</span>
                    <span className="text-slate-500 shrink-0">{new Date(a.created_at).toLocaleString()}</span>
                  </div>
                ))
              )}
            </div>
          </>
        )}
      </div>
    </div>
  );
};
