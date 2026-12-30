import React, { useCallback, useEffect, useState } from 'react';
import { Mail, RefreshCw, ShieldAlert } from 'lucide-react';
import { API_BASE_URL } from '../../config/api';
import { useAuth } from '../../contexts/AuthContext';

interface EmailHealth {
  provider: string;
  is_mock: boolean;
  credentials_configured: boolean;
  missing_env_vars: string[];
  from_address: string;
  from_name: string;
  status_counts: Record<string, number>;
  active_suppressions: number;
}

interface EmailLog {
  id: string;
  template_key: string;
  language: string;
  provider: string;
  recipient_email: string;
  subject: string;
  status: string;
  bounce_type: string | null;
  retry_count: number;
  last_error: string | null;
  created_at: string;
}

interface SuppressionRow {
  id: string;
  email: string;
  reason: string;
  source_provider: string | null;
  created_at: string;
}

const STATUS_BADGE: Record<string, string> = {
  delivered: 'bg-emerald-900/60 text-emerald-300 border-emerald-700',
  sent: 'bg-sky-900/60 text-sky-300 border-sky-700',
  accepted: 'bg-sky-900/60 text-sky-300 border-sky-700',
  queued: 'bg-amber-900/60 text-amber-300 border-amber-700',
  suppressed: 'bg-orange-900/60 text-orange-300 border-orange-700',
  bounced: 'bg-red-900/60 text-red-300 border-red-700',
  complained: 'bg-red-900/60 text-red-300 border-red-700',
  failed: 'bg-red-900/60 text-red-300 border-red-700',
};

export const EmailMonitoringPanel: React.FC = () => {
  const { token } = useAuth();
  const [health, setHealth] = useState<EmailHealth | null>(null);
  const [logs, setLogs] = useState<EmailLog[]>([]);
  const [suppressions, setSuppressions] = useState<SuppressionRow[]>([]);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!token) return;
    const headers = { Authorization: `Bearer ${token}` };
    const [hRes, lRes, sRes] = await Promise.all([
      fetch(`${API_BASE_URL}/admin/email/health`, { headers }),
      fetch(`${API_BASE_URL}/admin/email/logs?limit=25`, { headers }),
      fetch(`${API_BASE_URL}/admin/email/suppressions`, { headers }),
    ]);
    if (hRes.ok) setHealth(await hRes.json());
    if (lRes.ok) setLogs(await lRes.json());
    if (sRes.ok) setSuppressions(await sRes.json());
  }, [token]);

  useEffect(() => {
    load();
  }, [load]);

  const processRetries = async () => {
    if (!token) return;
    setBusy(true);
    setMessage(null);
    try {
      const res = await fetch(`${API_BASE_URL}/admin/email/process-retries`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}` },
      });
      if (res.ok) {
        const data = await res.json();
        setMessage(
          `Retry sweep: processed ${data.processed}, sent ${data.sent}, requeued ${data.requeued}, failed/suppressed ${data.dead_lettered}.`
        );
      }
      await load();
    } finally {
      setBusy(false);
    }
  };

  const liftSuppression = async (email: string) => {
    if (!token) return;
    setBusy(true);
    setMessage(null);
    try {
      const res = await fetch(
        `${API_BASE_URL}/admin/email/suppressions/${encodeURIComponent(email)}`,
        {
          method: 'DELETE',
          headers: {
            'Content-Type': 'application/json',
            Authorization: `Bearer ${token}`,
          },
          body: JSON.stringify({ reason: 'Lifted via platform admin dashboard' }),
        }
      );
      if (res.ok) setMessage(`Suppression lifted for ${email}.`);
      await load();
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="bg-slate-800/70 border border-slate-700 rounded-2xl p-4 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Mail className="w-4 h-4 text-sky-400" />
          <h2 className="text-sm font-bold">Transactional Email Service</h2>
          {health?.is_mock && (
            <span className="px-2 py-0.5 text-[10px] font-bold rounded bg-amber-900/70 text-amber-300 border border-amber-700">
              [MOCK]
            </span>
          )}
        </div>
        <button
          type="button"
          disabled={busy}
          onClick={processRetries}
          className="inline-flex items-center gap-1.5 px-3 py-1 rounded-lg bg-sky-700 hover:bg-sky-600 disabled:opacity-50 font-bold cursor-pointer"
        >
          <RefreshCw className="w-3.5 h-3.5" /> Process Retries
        </button>
      </div>

      {message && (
        <div className="text-[11px] bg-slate-900/80 border border-slate-700 rounded-lg px-3 py-2 text-sky-200">
          {message}
        </div>
      )}

      {health && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-[11px]">
          <div className="bg-slate-900/60 p-2.5 rounded-lg">
            <div className="text-slate-400">Provider</div>
            <div className="font-bold uppercase">{health.provider}</div>
          </div>
          <div className="bg-slate-900/60 p-2.5 rounded-lg">
            <div className="text-slate-400">Credentials</div>
            <div className={`font-bold ${health.credentials_configured ? 'text-emerald-300' : 'text-red-300'}`}>
              {health.credentials_configured ? 'Configured' : `Missing: ${health.missing_env_vars.join(', ')}`}
            </div>
          </div>
          <div className="bg-slate-900/60 p-2.5 rounded-lg">
            <div className="text-slate-400">Sender</div>
            <div className="font-bold truncate">{health.from_address}</div>
          </div>
          <div className="bg-slate-900/60 p-2.5 rounded-lg">
            <div className="text-slate-400">Active Suppressions</div>
            <div className="font-bold text-orange-300">{health.active_suppressions}</div>
          </div>
        </div>
      )}

      <div className="space-y-1.5">
        <h3 className="text-xs font-bold text-slate-300">Recent Delivery Logs</h3>
        {logs.length === 0 ? (
          <p className="text-slate-400">No transactional emails recorded yet.</p>
        ) : (
          <div className="space-y-1.5 max-h-60 overflow-y-auto">
            {logs.map((row) => (
              <div key={row.id} className="bg-slate-900/60 px-3 py-2 rounded-lg flex flex-wrap items-center justify-between gap-2 text-[11px]">
                <div className="min-w-0">
                  <span className={`inline-block px-1.5 py-0.5 rounded border font-bold uppercase mr-2 ${STATUS_BADGE[row.status] ?? 'bg-slate-800 text-slate-300 border-slate-600'}`}>
                    {row.status}
                  </span>
                  <strong>{row.template_key}</strong> ({row.language}) → {row.recipient_email}
                  {row.last_error && <span className="text-red-300 ml-2">{row.last_error}</span>}
                </div>
                <span className="text-slate-500 shrink-0">{new Date(row.created_at).toLocaleString()}</span>
              </div>
            ))}
          </div>
        )}
      </div>

      {suppressions.length > 0 && (
        <div className="space-y-1.5">
          <h3 className="text-xs font-bold text-orange-300 flex items-center gap-1">
            <ShieldAlert className="w-3.5 h-3.5" /> Suppressed Recipients
          </h3>
          {suppressions.map((sup) => (
            <div key={sup.id} className="bg-slate-900/60 px-3 py-2 rounded-lg flex items-center justify-between gap-2 text-[11px]">
              <span>
                <strong>{sup.email}</strong> — {sup.reason}
              </span>
              <button
                type="button"
                disabled={busy}
                onClick={() => liftSuppression(sup.email)}
                className="px-2 py-0.5 rounded bg-slate-700 hover:bg-slate-600 font-bold cursor-pointer"
              >
                Lift
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
