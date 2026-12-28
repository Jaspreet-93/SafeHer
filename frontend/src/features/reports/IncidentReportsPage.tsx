import React, { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle,
  FileLock2,
  Loader2,
  Paperclip,
  Plus,
  Trash2,
} from 'lucide-react';
import { API_BASE_URL } from '../../config/api';
import { useAuth } from '../../contexts/AuthContext';

interface AttachmentItem {
  id: string;
  original_filename: string;
  content_type: string;
  size_bytes: number;
  is_mock_storage: boolean;
  exif_stripped: boolean;
  malware_scan_status: string;
}

interface IncidentReportItem {
  id: string;
  category: string;
  title: string;
  description: string;
  incident_occurred_at: string;
  location_label: string | null;
  retention_delete_after: string | null;
  attachments: AttachmentItem[];
}

const CATEGORIES = [
  'harassment',
  'stalking',
  'assault',
  'unsafe_transport',
  'workplace',
  'online_abuse',
  'other',
];

export const IncidentReportsPage: React.FC = () => {
  const { token, isAuthenticated } = useAuth();
  const [reports, setReports] = useState<IncidentReportItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [category, setCategory] = useState('harassment');
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [occurredAt, setOccurredAt] = useState(new Date().toISOString().slice(0, 16));
  const [locationLabel, setLocationLabel] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const loadReports = useCallback(async () => {
    if (!token || !isAuthenticated) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE_URL}/incident-reports`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      setReports(await res.json());
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load reports.');
    } finally {
      setLoading(false);
    }
  }, [token, isAuthenticated]);

  useEffect(() => {
    loadReports();
  }, [loadReports]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token) return;
    setSubmitting(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE_URL}/incident-reports`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
        body: JSON.stringify({
          category,
          title: title.trim(),
          description: description.trim(),
          incident_occurred_at: new Date(occurredAt).toISOString(),
          location_label: locationLabel.trim() || null,
          retention_days: 180,
        }),
      });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(body.message || `HTTP ${res.status}`);
      setTitle('');
      setDescription('');
      setLocationLabel('');
      await loadReports();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save report.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleAttachFileMeta = async (reportId: string, file: File | undefined) => {
    if (!file || !token) return;
    setError(null);
    try {
      const res = await fetch(`${API_BASE_URL}/incident-reports/${reportId}/attachments`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
        body: JSON.stringify({
          filename: file.name,
          content_type: file.type || 'application/octet-stream',
          size_bytes: file.size,
        }),
      });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(body.message || `Attachment rejected (HTTP ${res.status})`);
      await loadReports();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not attach file metadata.');
    }
  };

  const handleDelete = async (reportId: string) => {
    if (!token) return;
    await fetch(`${API_BASE_URL}/incident-reports/${reportId}`, {
      method: 'DELETE',
      headers: { Authorization: `Bearer ${token}` },
    });
    await loadReports();
  };

  if (!isAuthenticated) {
    return (
      <div className="min-h-screen bg-slate-900 text-white flex items-center justify-center p-6">
        <div className="max-w-sm text-center space-y-2">
          <FileLock2 className="w-12 h-12 mx-auto text-emerald-400" />
          <h1 className="text-lg font-black">Private Incident Vault</h1>
          <p className="text-xs text-slate-400">
            Sign in to privately record and manage personal safety incidents. Nothing here is shared publicly.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-900 text-white py-8 px-4">
      <div className="max-w-4xl mx-auto space-y-6">
        <div>
          <h1 className="text-2xl font-black flex items-center gap-2">
            <FileLock2 className="w-6 h-6 text-emerald-400" />
            Private Incident Reports
          </h1>
          <p className="text-xs text-slate-400 mt-1">
            Strictly visible only to your account. Attachments in development use [MOCK] metadata storage (EXIF stripping &amp; malware scan not active).
          </p>
        </div>

        {error && (
          <div className="p-3 rounded-xl bg-rose-900/40 border border-rose-700 text-rose-200 text-xs flex gap-2">
            <AlertTriangle className="w-4 h-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <form
          onSubmit={handleCreate}
          className="bg-slate-800/70 border border-slate-700 rounded-2xl p-5 space-y-3 text-xs"
        >
          <h2 className="text-sm font-black">Record Private Incident</h2>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-white"
            >
              {CATEGORIES.map((c) => (
                <option key={c} value={c}>{c.replace(/_/g, ' ')}</option>
              ))}
            </select>
            <input
              required
              type="datetime-local"
              value={occurredAt}
              onChange={(e) => setOccurredAt(e.target.value)}
              className="rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-white"
            />
            <input
              value={locationLabel}
              onChange={(e) => setLocationLabel(e.target.value)}
              placeholder="Location / landmark (optional)"
              className="rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-white"
            />
          </div>
          <input
            required
            minLength={4}
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Incident title"
            className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-white"
          />
          <textarea
            required
            minLength={10}
            rows={3}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Factual description (stored privately)..."
            className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-white"
          />
          <button
            type="submit"
            disabled={submitting}
            className="px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 font-bold inline-flex items-center gap-1.5 cursor-pointer disabled:opacity-60"
          >
            {submitting ? <Loader2 className="w-4 h-4 animate-spin" /> : <Plus className="w-4 h-4" />}
            Save Private Report
          </button>
        </form>

        {loading ? (
          <div className="py-10 flex justify-center">
            <Loader2 className="w-7 h-7 animate-spin text-emerald-400" />
          </div>
        ) : reports.length === 0 ? (
          <div className="py-10 text-center bg-slate-800/40 border border-slate-700 rounded-2xl text-slate-400 text-xs">
            No private incident reports recorded.
          </div>
        ) : (
          <div className="space-y-3 text-xs">
            {reports.map((r) => (
              <div key={r.id} className="bg-slate-800/70 border border-slate-700 rounded-2xl p-4 space-y-2.5">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h3 className="font-bold text-sm text-white">{r.title}</h3>
                    <p className="text-slate-400">
                      {r.category.replace(/_/g, ' ')} · Occurred {new Date(r.incident_occurred_at).toLocaleString()}
                      {r.location_label ? ` · ${r.location_label}` : ''}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => handleDelete(r.id)}
                    aria-label={`Delete report ${r.title}`}
                    className="p-1.5 rounded-lg bg-rose-900/50 hover:bg-rose-800 text-rose-200 cursor-pointer"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>

                <p className="text-slate-300 whitespace-pre-wrap">{r.description}</p>

                <div className="flex flex-wrap items-center gap-2 pt-1">
                  <label className="px-3 py-1.5 rounded-lg bg-slate-700 hover:bg-slate-600 font-semibold inline-flex items-center gap-1.5 cursor-pointer">
                    <Paperclip className="w-3.5 h-3.5" />
                    <span>Add Evidence Metadata [MOCK]</span>
                    <input
                      type="file"
                      accept="image/jpeg,image/png,image/webp,application/pdf"
                      className="hidden"
                      onChange={(e) => {
                        handleAttachFileMeta(r.id, e.target.files?.[0]);
                        e.target.value = '';
                      }}
                    />
                  </label>
                  {r.retention_delete_after && (
                    <span className="text-[11px] text-slate-500">
                      Retention target: {new Date(r.retention_delete_after).toLocaleDateString()}
                    </span>
                  )}
                </div>

                {r.attachments.length > 0 && (
                  <div className="space-y-1 pt-2 border-t border-slate-700/60">
                    {r.attachments.map((att) => (
                      <div key={att.id} className="text-[11px] text-slate-300 bg-slate-900/60 rounded-lg px-3 py-1.5">
                        {att.original_filename} ({Math.round(att.size_bytes / 1024)} KB) ·{' '}
                        {att.is_mock_storage ? '[MOCK storage]' : 'stored'} · EXIF stripped: {att.exif_stripped ? 'yes' : 'no'} · Scan: {att.malware_scan_status}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
