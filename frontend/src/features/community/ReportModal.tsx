import React, { useState } from 'react';
import { AlertTriangle, CheckCircle2, Loader2, Shield, X } from 'lucide-react';
import { useAuth } from '../../contexts/AuthContext';
import { API_BASE_URL as API_BASE } from '../../config/api';

const CATEGORIES = [
  { value: 'street_lighting', label: 'Street Lighting' },
  { value: 'damaged_infrastructure', label: 'Damaged Infrastructure' },
  { value: 'unsafe_public_spaces', label: 'Unsafe Public Spaces' },
  { value: 'harassment', label: 'Harassment (location fuzzed for privacy)' },
  { value: 'transport_safety', label: 'Transport Safety' },
  { value: 'other', label: 'Other' },
] as const;

interface ReportModalProps {
  isOpen: boolean;
  onClose: () => void;
  defaultLat: number;
  defaultLng: number;
  onSubmitted: () => void;
}

export const ReportModal: React.FC<ReportModalProps> = ({
  isOpen,
  onClose,
  defaultLat,
  defaultLng,
  onSubmitted,
}) => {
  const { token, isAuthenticated } = useAuth();
  const [category, setCategory] = useState<string>('street_lighting');
  const [severity, setSeverity] = useState<'low' | 'medium' | 'high'>('medium');
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [latitude, setLatitude] = useState(String(defaultLat));
  const [longitude, setLongitude] = useState(String(defaultLng));
  const [isAnonymous, setIsAnonymous] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  if (!isOpen) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!isAuthenticated || !token) {
      setError('Please sign in first to submit a community safety report.');
      return;
    }

    setSubmitting(true);
    setError(null);
    setSuccessMsg(null);

    try {
      const res = await fetch(`${API_BASE}/community/reports`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          category,
          severity,
          title: title.trim(),
          description: description.trim(),
          latitude: Number(latitude),
          longitude: Number(longitude),
          is_anonymous: isAnonymous,
        }),
      });

      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.message || `Submission failed (HTTP ${res.status})`);
      }

      const data = await res.json();
      setSuccessMsg(
        data.possible_duplicate
          ? 'Report submitted for moderation. Note: a similar nearby report was detected.'
          : 'Report submitted for moderator review. It will appear publicly once verified.'
      );
      setTitle('');
      setDescription('');
      onSubmitted();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to submit report.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="report-modal-title"
    >
      <div className="bg-slate-900 border border-slate-700 rounded-2xl max-w-lg w-full p-6 text-white shadow-2xl max-h-[90vh] overflow-y-auto">
        <div className="flex items-start justify-between gap-3 mb-4">
          <div>
            <h2 id="report-modal-title" className="text-lg font-black">
              Report Safety Issue
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">
              Reports enter moderation before public display. Reporter identity is never published.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close report modal"
            className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 cursor-pointer"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {error && (
          <div className="mb-4 p-3 rounded-xl bg-rose-900/40 border border-rose-700 text-rose-200 text-xs flex gap-2">
            <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
            <span>{error}</span>
          </div>
        )}

        {successMsg && (
          <div className="mb-4 p-3 rounded-xl bg-emerald-900/40 border border-emerald-700 text-emerald-200 text-xs flex gap-2">
            <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" />
            <span>{successMsg}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4 text-xs">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <label className="block space-y-1">
              <span className="font-semibold text-slate-300">Category</span>
              <select
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                className="w-full rounded-lg bg-slate-800 border border-slate-700 px-3 py-2 text-white"
              >
                {CATEGORIES.map((c) => (
                  <option key={c.value} value={c.value}>
                    {c.label}
                  </option>
                ))}
              </select>
            </label>

            <label className="block space-y-1">
              <span className="font-semibold text-slate-300">Severity</span>
              <select
                value={severity}
                onChange={(e) => setSeverity(e.target.value as 'low' | 'medium' | 'high')}
                className="w-full rounded-lg bg-slate-800 border border-slate-700 px-3 py-2 text-white"
              >
                <option value="low">Low</option>
                <option value="medium">Medium</option>
                <option value="high">High</option>
              </select>
            </label>
          </div>

          <label className="block space-y-1">
            <span className="font-semibold text-slate-300">Summary Title</span>
            <input
              required
              minLength={4}
              maxLength={160}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g., Unlit walkway outside metro exit"
              className="w-full rounded-lg bg-slate-800 border border-slate-700 px-3 py-2 text-white"
            />
          </label>

          <label className="block space-y-1">
            <span className="font-semibold text-slate-300">Details (avoid naming private individuals)</span>
            <textarea
              required
              minLength={10}
              maxLength={2000}
              rows={3}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Describe the issue and typical hours affected."
              className="w-full rounded-lg bg-slate-800 border border-slate-700 px-3 py-2 text-white"
            />
          </label>

          <div className="grid grid-cols-2 gap-3">
            <label className="block space-y-1">
              <span className="font-semibold text-slate-300">Latitude</span>
              <input
                required
                type="number"
                step="any"
                min={-90}
                max={90}
                value={latitude}
                onChange={(e) => setLatitude(e.target.value)}
                className="w-full rounded-lg bg-slate-800 border border-slate-700 px-3 py-2 text-white"
              />
            </label>
            <label className="block space-y-1">
              <span className="font-semibold text-slate-300">Longitude</span>
              <input
                required
                type="number"
                step="any"
                min={-180}
                max={180}
                value={longitude}
                onChange={(e) => setLongitude(e.target.value)}
                className="w-full rounded-lg bg-slate-800 border border-slate-700 px-3 py-2 text-white"
              />
            </label>
          </div>

          <label className="flex items-start gap-2.5 p-3 rounded-xl bg-slate-800/70 border border-slate-700 cursor-pointer">
            <input
              type="checkbox"
              checked={isAnonymous}
              onChange={(e) => setIsAnonymous(e.target.checked)}
              className="mt-0.5 accent-rose-500"
            />
            <span>
              <span className="font-semibold text-slate-200 flex items-center gap-1">
                <Shield className="w-3.5 h-3.5 text-emerald-400" />
                Submit pseudonymously (recommended)
              </span>
              <span className="text-slate-400 block mt-0.5">
                Public APIs never show your identity. Only authorized moderators can reveal it with an audit log entry.
              </span>
            </span>
          </label>

          <div className="flex gap-3 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="flex-1 py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 font-semibold text-slate-200 cursor-pointer"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="flex-1 py-2.5 rounded-xl bg-rose-600 hover:bg-rose-500 font-bold text-white flex items-center justify-center gap-2 cursor-pointer disabled:opacity-60"
            >
              {submitting && <Loader2 className="w-4 h-4 animate-spin" />}
              <span>Submit Report</span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
