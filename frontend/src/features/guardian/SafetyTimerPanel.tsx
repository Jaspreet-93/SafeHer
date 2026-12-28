import React, { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Loader2,
  Plus,
  Timer,
  XCircle,
} from 'lucide-react';
import { API_BASE_URL } from '../../config/api';
import { useAuth } from '../../contexts/AuthContext';

interface ContactOption {
  id: string;
  name: string;
  is_verified: boolean;
}

interface SafetyTimerItem {
  id: string;
  label: string;
  note: string | null;
  duration_minutes: number;
  grace_window_minutes: number;
  status: string;
  expires_at: string;
  grace_expires_at: string | null;
  escalation_reason: string | null;
  escalation_dispatch_status: string | null;
  created_at: string;
}

function formatRemaining(targetIso: string, nowMs: number): string {
  const diffSec = Math.floor((new Date(targetIso).getTime() - nowMs) / 1000);
  if (diffSec <= 0) return '00:00';
  const m = Math.floor(diffSec / 60);
  const s = diffSec % 60;
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
}

export const SafetyTimerPanel: React.FC = () => {
  const { token, isAuthenticated } = useAuth();
  const [timers, setTimers] = useState<SafetyTimerItem[]>([]);
  const [contacts, setContacts] = useState<ContactOption[]>([]);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [nowMs, setNowMs] = useState(Date.now());

  const [label, setLabel] = useState('');
  const [durationMinutes, setDurationMinutes] = useState(30);
  const [graceMinutes, setGraceMinutes] = useState(5);
  const [selectedContacts, setSelectedContacts] = useState<string[]>([]);

  const loadData = useCallback(async () => {
    if (!token || !isAuthenticated) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const [tRes, cRes] = await Promise.all([
        fetch(`${API_BASE_URL}/timers`, { headers: { Authorization: `Bearer ${token}` } }),
        fetch(`${API_BASE_URL}/contacts`, { headers: { Authorization: `Bearer ${token}` } }),
      ]);
      if (!tRes.ok) throw new Error(`Failed to load timers (HTTP ${tRes.status})`);
      setTimers(await tRes.json());
      if (cRes.ok) setContacts(await cRes.json());
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load safety timers.');
    } finally {
      setLoading(false);
    }
  }, [token, isAuthenticated]);

  useEffect(() => {
    loadData();
    const tick = setInterval(() => setNowMs(Date.now()), 1000);
    const poll = token ? setInterval(loadData, 15000) : undefined;
    return () => {
      clearInterval(tick);
      if (poll) clearInterval(poll);
    };
  }, [loadData, token]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token) return;
    setSubmitting(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE_URL}/timers`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          label: label.trim(),
          duration_minutes: durationMinutes,
          reminder_minutes_before: Math.min(5, Math.max(0, durationMinutes - 1)),
          grace_window_minutes: graceMinutes,
          contact_ids: selectedContacts,
        }),
      });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(body.message || `Could not create timer (HTTP ${res.status})`);
      setLabel('');
      setSelectedContacts([]);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Timer creation failed.');
    } finally {
      setSubmitting(false);
    }
  };

  const act = async (timerId: string, action: 'extend' | 'confirm' | 'cancel') => {
    if (!token) return;
    setError(null);
    try {
      const res = await fetch(`${API_BASE_URL}/timers/${timerId}/${action}`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`,
        },
        body: action === 'extend' ? JSON.stringify({ extend_minutes: 15 }) : undefined,
      });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(body.message || `Action failed (HTTP ${res.status})`);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Timer action failed.');
    }
  };

  if (!isAuthenticated) {
    return (
      <div className="bg-slate-800/60 border border-slate-700 rounded-2xl p-6 text-center text-sm text-slate-300">
        Sign in to create server-side safety timers that persist even if you close the app.
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {error && (
        <div className="p-3 rounded-xl bg-rose-900/40 border border-rose-700 text-rose-200 text-xs flex gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      <form
        onSubmit={handleCreate}
        className="bg-slate-800/70 border border-slate-700 rounded-2xl p-5 space-y-4 text-xs"
      >
        <h2 className="text-sm font-black text-white flex items-center gap-2">
          <Timer className="w-4 h-4 text-amber-400" />
          Start a Safety Timer
        </h2>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <input
            required
            minLength={2}
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            placeholder="Label (e.g., Walking home from gym)"
            className="rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-white"
          />
          <label className="block space-y-1">
            <span className="text-slate-400">Duration (min)</span>
            <input
              type="number"
              min={1}
              max={1440}
              value={durationMinutes}
              onChange={(e) => setDurationMinutes(Number(e.target.value))}
              className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-white"
            />
          </label>
          <label className="block space-y-1">
            <span className="text-slate-400">Prompt grace (min)</span>
            <input
              type="number"
              min={1}
              max={30}
              value={graceMinutes}
              onChange={(e) => setGraceMinutes(Number(e.target.value))}
              className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-white"
            />
          </label>
        </div>

        <div className="flex flex-wrap gap-2">
          {[15, 30, 60].map((preset) => (
            <button
              key={preset}
              type="button"
              onClick={() => setDurationMinutes(preset)}
              className={`px-3 py-1 rounded-lg font-semibold cursor-pointer ${
                durationMinutes === preset
                  ? 'bg-amber-500 text-slate-950'
                  : 'bg-slate-700 text-slate-200'
              }`}
            >
              {preset}m
            </button>
          ))}
        </div>

        {contacts.length > 0 && (
          <div className="flex flex-wrap gap-2">
            {contacts.map((c) => (
              <button
                key={c.id}
                type="button"
                onClick={() =>
                  setSelectedContacts((prev) =>
                    prev.includes(c.id) ? prev.filter((x) => x !== c.id) : [...prev, c.id]
                  )
                }
                className={`px-3 py-1.5 rounded-full font-semibold border cursor-pointer ${
                  selectedContacts.includes(c.id)
                    ? 'bg-amber-500 border-amber-300 text-slate-950'
                    : 'bg-slate-900 border-slate-700 text-slate-300'
                }`}
              >
                {c.name} {!c.is_verified ? '(unverified)' : ''}
              </button>
            ))}
          </div>
        )}

        <button
          type="submit"
          disabled={submitting}
          className="px-4 py-2.5 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-bold inline-flex items-center gap-2 cursor-pointer disabled:opacity-60"
        >
          {submitting ? <Loader2 className="w-4 h-4 animate-spin" /> : <Plus className="w-4 h-4" />}
          Start Safety Timer
        </button>
      </form>

      {loading ? (
        <div className="py-10 flex justify-center">
          <Loader2 className="w-7 h-7 animate-spin text-amber-400" />
        </div>
      ) : timers.length === 0 ? (
        <div className="py-10 text-center bg-slate-800/40 border border-slate-700 rounded-2xl text-slate-400 text-xs">
          No safety timers created yet.
        </div>
      ) : (
        <div className="space-y-3">
          {timers.map((t) => {
            const isRunning = t.status === 'running' || t.status === 'reminder_sent';
            const inGrace = t.status === 'expired_grace';
            return (
              <div
                key={t.id}
                className={`rounded-2xl p-4 border text-xs space-y-3 ${
                  inGrace
                    ? 'bg-amber-900/30 border-amber-500'
                    : t.status === 'escalated'
                      ? 'bg-rose-900/30 border-rose-600'
                      : 'bg-slate-800/70 border-slate-700'
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h3 className="font-bold text-sm text-white">{t.label}</h3>
                    <p className="text-slate-400">
                      Expires: {new Date(t.expires_at).toLocaleTimeString()} · Status: {t.status.replace(/_/g, ' ')}
                    </p>
                  </div>
                  {(isRunning || inGrace) && (
                    <span className="font-mono text-xl font-black text-amber-300">
                      {formatRemaining(inGrace && t.grace_expires_at ? t.grace_expires_at : t.expires_at, nowMs)}
                    </span>
                  )}
                </div>

                {inGrace && (
                  <div className="p-2.5 rounded-lg bg-amber-500/20 border border-amber-400/50 text-amber-100">
                    <strong>Timer expired — are you OK?</strong> Confirm safe before grace expires to stop contact alerts.
                  </div>
                )}

                {t.escalation_reason && (
                  <div className="p-2.5 rounded-lg bg-rose-950/60 border border-rose-700 text-rose-200">
                    <p>{t.escalation_reason}</p>
                    <p className="mt-1 font-semibold">
                      Notification status [MOCK in dev]: {t.escalation_dispatch_status || 'unknown'}
                    </p>
                  </div>
                )}

                {(isRunning || inGrace) && (
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={() => act(t.id, 'confirm')}
                      className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white font-bold inline-flex items-center gap-1 cursor-pointer"
                    >
                      <CheckCircle2 className="w-3.5 h-3.5" /> I Am Safe
                    </button>
                    <button
                      type="button"
                      onClick={() => act(t.id, 'extend')}
                      className="px-3 py-1.5 rounded-lg bg-slate-700 hover:bg-slate-600 text-white font-semibold cursor-pointer"
                    >
                      +15 min
                    </button>
                    <button
                      type="button"
                      onClick={() => act(t.id, 'cancel')}
                      className="px-3 py-1.5 rounded-lg bg-slate-900 hover:bg-slate-700 text-slate-300 font-semibold inline-flex items-center gap-1 cursor-pointer"
                    >
                      <XCircle className="w-3.5 h-3.5" /> Cancel
                    </button>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
