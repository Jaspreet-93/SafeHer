import React, { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle,
  History,
  Loader2,
  Play,
  Plus,
  ShieldCheck,
  Trash2,
} from 'lucide-react';
import { API_BASE_URL } from '../../config/api';
import { useAuth } from '../../contexts/AuthContext';

interface AutomationRule {
  id: string;
  name: string;
  trigger_event: string;
  action_type: string;
  consent_granted: boolean;
  is_enabled: boolean;
  created_at: string;
}

interface AutomationExecution {
  id: string;
  status: string;
  details: string | null;
  executed_at: string;
}

const TRIGGERS = [
  'sos_activated',
  'journey_started',
  'journey_checkin_missed',
  'timer_expired',
  'location_sharing_started',
  'location_sharing_stopped',
];

const ACTIONS = [
  'notify_contacts',
  'send_email',
  'send_push',
  'record_event',
  'request_checkin',
];

export const AutomationPanel: React.FC = () => {
  const { token, isAuthenticated } = useAuth();
  const [rules, setRules] = useState<AutomationRule[]>([]);
  const [logs, setLogs] = useState<Record<string, AutomationExecution[]>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [name, setName] = useState('');
  const [triggerEvent, setTriggerEvent] = useState('journey_checkin_missed');
  const [actionType, setActionType] = useState('record_event');
  const [consentGranted, setConsentGranted] = useState(false);

  const loadRules = useCallback(async () => {
    if (!token || !isAuthenticated) {
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      const res = await fetch(`${API_BASE_URL}/automations`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      setRules(await res.json());
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load automations.');
    } finally {
      setLoading(false);
    }
  }, [token, isAuthenticated]);

  useEffect(() => {
    loadRules();
  }, [loadRules]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token) return;
    setError(null);
    try {
      const res = await fetch(`${API_BASE_URL}/automations`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
        body: JSON.stringify({
          name: name.trim(),
          trigger_event: triggerEvent,
          action_type: actionType,
          consent_granted: consentGranted,
          is_enabled: consentGranted || actionType === 'record_event' || actionType === 'request_checkin',
        }),
      });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(body.message || `HTTP ${res.status}`);
      setName('');
      setConsentGranted(false);
      await loadRules();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create rule.');
    }
  };

  const handleTest = async (ruleId: string) => {
    if (!token) return;
    setError(null);
    try {
      const res = await fetch(`${API_BASE_URL}/automations/${ruleId}/test-trigger`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok) throw new Error(`Test trigger failed (HTTP ${res.status})`);
      const logRes = await fetch(`${API_BASE_URL}/automations/${ruleId}/executions`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (logRes.ok) {
        const rows = await logRes.json();
        setLogs((prev) => ({ ...prev, [ruleId]: rows }));
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Trigger failed.');
    }
  };

  const handleDelete = async (ruleId: string) => {
    if (!token) return;
    await fetch(`${API_BASE_URL}/automations/${ruleId}`, {
      method: 'DELETE',
      headers: { Authorization: `Bearer ${token}` },
    });
    await loadRules();
  };

  if (!isAuthenticated) {
    return (
      <div className="bg-slate-800/60 border border-slate-700 rounded-2xl p-6 text-center text-sm text-slate-300">
        Sign in to configure consent-gated safety automations.
      </div>
    );
  }

  return (
    <div className="space-y-5 text-xs">
      {error && (
        <div className="p-3 rounded-xl bg-rose-900/40 border border-rose-700 text-rose-200 flex gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      <form
        onSubmit={handleCreate}
        className="bg-slate-800/70 border border-slate-700 rounded-2xl p-5 space-y-3"
      >
        <h2 className="text-sm font-black text-white">Create Automation Rule</h2>
        <p className="text-slate-400">
          Rules run independently from SOS and never delay emergency calling. External dispatches are [MOCK] in dev.
        </p>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <input
            required
            minLength={2}
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Rule name"
            className="rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-white"
          />
          <select
            value={triggerEvent}
            onChange={(e) => setTriggerEvent(e.target.value)}
            className="rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-white"
          >
            {TRIGGERS.map((t) => (
              <option key={t} value={t}>{t.replace(/_/g, ' ')}</option>
            ))}
          </select>
          <select
            value={actionType}
            onChange={(e) => setActionType(e.target.value)}
            className="rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-white"
          >
            {ACTIONS.map((a) => (
              <option key={a} value={a}>{a.replace(/_/g, ' ')}</option>
            ))}
          </select>
        </div>

        <label className="flex items-center gap-2 text-slate-300 cursor-pointer">
          <input
            type="checkbox"
            checked={consentGranted}
            onChange={(e) => setConsentGranted(e.target.checked)}
            className="accent-emerald-500"
          />
          <ShieldCheck className="w-4 h-4 text-emerald-400" />
          <span>I explicitly authorize this rule (required for notify/email/push actions)</span>
        </label>

        <button
          type="submit"
          className="px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-bold inline-flex items-center gap-1.5 cursor-pointer"
        >
          <Plus className="w-4 h-4" /> Save Rule
        </button>
      </form>

      {loading ? (
        <div className="py-8 flex justify-center">
          <Loader2 className="w-6 h-6 animate-spin text-emerald-400" />
        </div>
      ) : rules.length === 0 ? (
        <div className="py-8 text-center text-slate-400 bg-slate-800/40 rounded-2xl border border-slate-700">
          No automation rules configured yet.
        </div>
      ) : (
        <div className="space-y-3">
          {rules.map((r) => (
            <div key={r.id} className="bg-slate-800/70 border border-slate-700 rounded-2xl p-4 space-y-2">
              <div className="flex items-center justify-between gap-2">
                <div>
                  <div className="font-bold text-sm text-white">{r.name}</div>
                  <div className="text-slate-400">
                    When <strong>{r.trigger_event}</strong> → <strong>{r.action_type}</strong>
                    {r.consent_granted ? ' · Consent granted' : ' · No consent'}
                  </div>
                </div>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => handleTest(r.id)}
                    className="px-2.5 py-1.5 rounded-lg bg-slate-700 hover:bg-slate-600 font-semibold inline-flex items-center gap-1 cursor-pointer"
                  >
                    <Play className="w-3.5 h-3.5" /> Test Run
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDelete(r.id)}
                    aria-label={`Delete rule ${r.name}`}
                    className="p-1.5 rounded-lg bg-rose-900/50 hover:bg-rose-800 text-rose-200 cursor-pointer"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>

              {(logs[r.id] || []).length > 0 && (
                <div className="pt-2 border-t border-slate-700/70 space-y-1">
                  <div className="text-slate-400 font-semibold flex items-center gap-1">
                    <History className="w-3.5 h-3.5" /> Recent Audit Runs
                  </div>
                  {logs[r.id].map((ex) => (
                    <div key={ex.id} className="text-[11px] text-slate-300 bg-slate-900/60 p-2 rounded-lg">
                      <span className="font-bold uppercase text-emerald-300">{ex.status}</span> — {ex.details}
                    </div>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
