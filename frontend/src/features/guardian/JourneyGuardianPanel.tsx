import React, { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Loader2,
  MapPin,
  Navigation,
  Plus,
  Route,
  XCircle,
} from 'lucide-react';
import { API_BASE_URL } from '../../config/api';
import { useAuth } from '../../contexts/AuthContext';
import { useGeolocation } from '../../hooks/useGeolocation';

interface ContactOption {
  id: string;
  name: string;
  is_verified: boolean;
  location_permission: string;
}

interface JourneyItem {
  id: string;
  title: string;
  origin_label: string | null;
  destination_label: string;
  status: string;
  eta_at: string | null;
  checkin_interval_minutes: number;
  next_checkin_due_at: string;
  grace_window_minutes: number;
  grace_expires_at: string | null;
  last_lat: number | null;
  last_lng: number | null;
  last_accuracy_m: number | null;
  last_location_at: string | null;
  escalation_reason: string | null;
  escalation_dispatch_status: string | null;
  created_at: string;
}

export const JourneyGuardianPanel: React.FC = () => {
  const { token, isAuthenticated } = useAuth();
  const geo = useGeolocation(false);

  const [journeys, setJourneys] = useState<JourneyItem[]>([]);
  const [contacts, setContacts] = useState<ContactOption[]>([]);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [title, setTitle] = useState('');
  const [originLabel, setOriginLabel] = useState('');
  const [destinationLabel, setDestinationLabel] = useState('');
  const [etaMinutes, setEtaMinutes] = useState(45);
  const [intervalMinutes, setIntervalMinutes] = useState(15);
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
      const [jRes, cRes] = await Promise.all([
        fetch(`${API_BASE_URL}/journeys`, { headers: { Authorization: `Bearer ${token}` } }),
        fetch(`${API_BASE_URL}/contacts`, { headers: { Authorization: `Bearer ${token}` } }),
      ]);
      if (!jRes.ok) throw new Error(`Failed to load journeys (HTTP ${jRes.status})`);
      setJourneys(await jRes.json());
      if (cRes.ok) setContacts(await cRes.json());
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load journeys.');
    } finally {
      setLoading(false);
    }
  }, [token, isAuthenticated]);

  useEffect(() => {
    loadData();
    if (!token) return;
    const poll = setInterval(loadData, 15000);
    return () => clearInterval(poll);
  }, [loadData, token]);

  const toggleContact = (id: string) => {
    setSelectedContacts((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
    );
  };

  const handleStartJourney = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token) return;
    setSubmitting(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE_URL}/journeys`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          title: title.trim(),
          origin_label: originLabel.trim() || null,
          origin_lat: geo.latitude,
          origin_lng: geo.longitude,
          destination_label: destinationLabel.trim(),
          eta_minutes: etaMinutes,
          checkin_interval_minutes: intervalMinutes,
          grace_window_minutes: graceMinutes,
          contact_ids: selectedContacts,
        }),
      });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(body.message || `Could not start journey (HTTP ${res.status})`);
      setTitle('');
      setOriginLabel('');
      setDestinationLabel('');
      setSelectedContacts([]);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to start journey.');
    } finally {
      setSubmitting(false);
    }
  };

  const act = async (journeyId: string, action: 'checkin' | 'extend' | 'end' | 'cancel') => {
    if (!token) return;
    setError(null);
    const body =
      action === 'checkin'
        ? {
            latitude: geo.latitude,
            longitude: geo.longitude,
            accuracy_m: geo.accuracy,
          }
        : action === 'extend'
          ? { extend_minutes: 15 }
          : undefined;
    try {
      const res = await fetch(`${API_BASE_URL}/journeys/${journeyId}/${action}`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`,
        },
        body: body ? JSON.stringify(body) : undefined,
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.message || `Action failed (HTTP ${res.status})`);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Journey action failed.');
    }
  };

  if (!isAuthenticated) {
    return (
      <div className="bg-slate-800/60 border border-slate-700 rounded-2xl p-6 text-center text-sm text-slate-300">
        Sign in to start monitored journeys and configure check-in rules.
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

      {/* Start Journey Form */}
      <form
        onSubmit={handleStartJourney}
        className="bg-slate-800/70 border border-slate-700 rounded-2xl p-5 space-y-4 text-xs"
      >
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-black text-white flex items-center gap-2">
            <Route className="w-4 h-4 text-rose-400" />
            Start a Monitored Journey
          </h2>
          <span className="text-[11px] text-slate-400">
            {geo.latitude ? `GPS ±${Math.round(geo.accuracy ?? 0)}m` : 'GPS unavailable'}
          </span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <input
            required
            minLength={2}
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Journey name (e.g., Evening cab)"
            className="rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-white"
          />
          <input
            value={originLabel}
            onChange={(e) => setOriginLabel(e.target.value)}
            placeholder="Starting point (optional)"
            className="rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-white"
          />
          <input
            required
            minLength={2}
            value={destinationLabel}
            onChange={(e) => setDestinationLabel(e.target.value)}
            placeholder="Destination (required)"
            className="rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-white"
          />
        </div>

        <div className="grid grid-cols-3 gap-3">
          <label className="block space-y-1">
            <span className="text-slate-400">ETA (min)</span>
            <input
              type="number"
              min={5}
              max={1440}
              value={etaMinutes}
              onChange={(e) => setEtaMinutes(Number(e.target.value))}
              className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-white"
            />
          </label>
          <label className="block space-y-1">
            <span className="text-slate-400">Check-in every (min)</span>
            <input
              type="number"
              min={1}
              max={240}
              value={intervalMinutes}
              onChange={(e) => setIntervalMinutes(Number(e.target.value))}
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

        {contacts.length > 0 && (
          <div className="space-y-1.5">
            <span className="text-slate-400 block">
              Trusted contacts (only verified contacts with &ldquo;journeys/always&rdquo; permission receive location)
            </span>
            <div className="flex flex-wrap gap-2">
              {contacts.map((c) => (
                <button
                  key={c.id}
                  type="button"
                  onClick={() => toggleContact(c.id)}
                  className={`px-3 py-1.5 rounded-full font-semibold border cursor-pointer ${
                    selectedContacts.includes(c.id)
                      ? 'bg-rose-600 border-rose-400 text-white'
                      : 'bg-slate-900 border-slate-700 text-slate-300'
                  }`}
                >
                  {c.name} {!c.is_verified ? '(unverified)' : `(${c.location_permission})`}
                </button>
              ))}
            </div>
          </div>
        )}

        <button
          type="submit"
          disabled={submitting}
          className="px-4 py-2.5 rounded-xl bg-rose-600 hover:bg-rose-500 text-white font-bold inline-flex items-center gap-2 cursor-pointer disabled:opacity-60"
        >
          {submitting ? <Loader2 className="w-4 h-4 animate-spin" /> : <Plus className="w-4 h-4" />}
          Start Journey Guardian
        </button>
      </form>

      {/* Journey List */}
      {loading ? (
        <div className="py-10 flex justify-center">
          <Loader2 className="w-7 h-7 animate-spin text-rose-400" />
        </div>
      ) : journeys.length === 0 ? (
        <div className="py-10 text-center bg-slate-800/40 border border-slate-700 rounded-2xl text-slate-400 text-xs">
          No journeys yet. Start one above before commuting.
        </div>
      ) : (
        <div className="space-y-3">
          {journeys.map((j) => {
            const needsResponse = j.status === 'awaiting_checkin_response';
            const isActive = j.status === 'active' || needsResponse;
            return (
              <div
                key={j.id}
                className={`rounded-2xl p-4 border text-xs space-y-3 ${
                  needsResponse
                    ? 'bg-amber-900/30 border-amber-500'
                    : j.status === 'escalated'
                      ? 'bg-rose-900/30 border-rose-600'
                      : 'bg-slate-800/70 border-slate-700'
                }`}
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <h3 className="font-bold text-sm text-white">{j.title}</h3>
                    <p className="text-slate-300 flex items-center gap-1 mt-0.5">
                      <MapPin className="w-3.5 h-3.5 text-rose-400" />
                      {j.origin_label ? `${j.origin_label} -> ` : ''}
                      {j.destination_label}
                    </p>
                  </div>
                  <span className="px-2.5 py-0.5 rounded-full bg-slate-900 border border-slate-600 uppercase font-bold text-[10px]">
                    {j.status.replace(/_/g, ' ')}
                  </span>
                </div>

                {needsResponse && (
                  <div className="p-2.5 rounded-lg bg-amber-500/20 border border-amber-400/50 text-amber-100">
                    <strong>Are you OK?</strong> Check-in overdue. Tap &ldquo;I&apos;m OK&rdquo; before{' '}
                    {j.grace_expires_at ? new Date(j.grace_expires_at).toLocaleTimeString() : 'grace expires'}{' '}
                    to prevent notifying trusted contacts.
                  </div>
                )}

                {j.escalation_reason && (
                  <div className="p-2.5 rounded-lg bg-rose-950/60 border border-rose-700 text-rose-200">
                    <p>{j.escalation_reason}</p>
                    <p className="mt-1 font-semibold">
                      Notification status [MOCK in dev]: {j.escalation_dispatch_status || 'unknown'}
                    </p>
                  </div>
                )}

                <div className="flex flex-wrap gap-4 text-slate-400">
                  <span className="flex items-center gap-1">
                    <Clock className="w-3.5 h-3.5" />
                    Next check-in: {new Date(j.next_checkin_due_at).toLocaleTimeString()}
                  </span>
                  {j.last_location_at && (
                    <span className="flex items-center gap-1">
                      <Navigation className="w-3.5 h-3.5" />
                      Last fix: {new Date(j.last_location_at).toLocaleTimeString()}
                      {j.last_accuracy_m ? ` (±${Math.round(j.last_accuracy_m)}m)` : ''}
                    </span>
                  )}
                </div>

                {isActive && (
                  <div className="flex flex-wrap gap-2 pt-1">
                    <button
                      type="button"
                      onClick={() => act(j.id, 'checkin')}
                      className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white font-bold inline-flex items-center gap-1 cursor-pointer"
                    >
                      <CheckCircle2 className="w-3.5 h-3.5" /> I&apos;m OK (Check In)
                    </button>
                    <button
                      type="button"
                      onClick={() => act(j.id, 'extend')}
                      className="px-3 py-1.5 rounded-lg bg-slate-700 hover:bg-slate-600 text-white font-semibold cursor-pointer"
                    >
                      +15 min
                    </button>
                    <button
                      type="button"
                      onClick={() => act(j.id, 'end')}
                      className="px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-500 text-white font-semibold cursor-pointer"
                    >
                      Arrived Safely
                    </button>
                    <button
                      type="button"
                      onClick={() => act(j.id, 'cancel')}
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
