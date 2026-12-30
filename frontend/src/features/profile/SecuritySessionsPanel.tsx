import React, { useCallback, useEffect, useState } from 'react';
import { CheckCircle2, Laptop, MailCheck, Phone, ShieldAlert, Trash2 } from 'lucide-react';
import { API_BASE_URL } from '../../config/api';
import { useAuth } from '../../contexts/AuthContext';

interface SessionRow {
  id: string;
  device_name: string | null;
  ip_address: string | null;
  created_at: string;
  expires_at: string;
}

interface SecuritySessionsPanelProps {
  emailVerified: boolean;
  phoneVerified: boolean;
  phoneNumber: string | null;
  onChanged: () => void;
}

export const SecuritySessionsPanel: React.FC<SecuritySessionsPanelProps> = ({
  emailVerified,
  phoneVerified,
  phoneNumber,
  onChanged,
}) => {
  const { token, logout } = useAuth();
  const [sessions, setSessions] = useState<SessionRow[]>([]);
  const [otpInput, setOtpInput] = useState('');
  const [phoneInput, setPhoneInput] = useState(phoneNumber || '');
  const [erasePassword, setErasePassword] = useState('');
  const [eraseOpen, setEraseOpen] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadSessions = useCallback(async () => {
    if (!token) return;
    const res = await fetch(`${API_BASE_URL}/auth/sessions`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    if (res.ok) setSessions(await res.json());
  }, [token]);

  useEffect(() => {
    loadSessions();
  }, [loadSessions]);

  const sendEmailVerify = async () => {
    if (!token) return;
    setError(null);
    setFeedback(null);
    const res = await fetch(`${API_BASE_URL}/auth/verify-email/request`, {
      method: 'POST',
      headers: { Authorization: `Bearer ${token}` },
    });
    const data = await res.json();
    if (!res.ok) {
      setError(data.detail || 'Could not request email verification.');
      return;
    }
    setFeedback(
      `${data.message || 'Verification email requested.'}${data.is_mock ? ' [MOCK provider in dev]' : ''}`
    );
  };

  const sendPhoneOtp = async () => {
    if (!token) return;
    setError(null);
    setFeedback(null);
    const res = await fetch(`${API_BASE_URL}/auth/verify-phone/request`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
      body: JSON.stringify({ phone_number: phoneInput || undefined }),
    });
    const data = await res.json();
    if (!res.ok) {
      setError(data.detail || 'Could not send OTP.');
      return;
    }
    setFeedback(
      `OTP dispatch status: ${data.status}${data.is_mock ? ' [MOCK SMS provider in dev]' : ''}`
    );
  };

  const confirmPhoneOtp = async () => {
    if (!token) return;
    setError(null);
    setFeedback(null);
    const res = await fetch(`${API_BASE_URL}/auth/verify-phone/confirm`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
      body: JSON.stringify({ otp_code: otpInput }),
    });
    const data = await res.json();
    if (!res.ok) {
      setError(data.detail || 'Invalid OTP.');
      return;
    }
    setOtpInput('');
    setFeedback('Phone number verified.');
    onChanged();
  };

  const revokeOne = async (sessionId: string) => {
    if (!token) return;
    await fetch(`${API_BASE_URL}/auth/sessions/${sessionId}`, {
      method: 'DELETE',
      headers: { Authorization: `Bearer ${token}` },
    });
    await loadSessions();
  };

  const hardErase = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token) return;
    setError(null);
    const res = await fetch(`${API_BASE_URL}/users/me/erase`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
      body: JSON.stringify({ password: erasePassword, confirm: true }),
    });
    const data = await res.json();
    if (!res.ok) {
      setError(data.detail || 'Hard erasure failed.');
      return;
    }
    await logout();
  };

  return (
    <div className="bg-white p-6 rounded-2xl border border-slate-200 shadow-sm space-y-5">
      <h3 className="font-bold text-slate-900 text-base border-b border-slate-100 pb-3">
        Verification, Active Sessions & Permanent Erasure
      </h3>

      {feedback && (
        <div className="p-2.5 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs">
          {feedback}
        </div>
      )}
      {error && (
        <div className="p-2.5 rounded-lg bg-red-50 border border-red-200 text-red-700 text-xs">
          {error}
        </div>
      )}

      {/* Verification Status */}
      <div className="grid sm:grid-cols-2 gap-4 text-xs">
        <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 space-y-2">
          <div className="flex items-center justify-between">
            <span className="font-semibold flex items-center gap-1.5">
              <MailCheck className="w-4 h-4 text-brand-600" /> Email Verification
            </span>
            {emailVerified ? (
              <span className="inline-flex items-center gap-1 text-emerald-700 font-bold">
                <CheckCircle2 className="w-3.5 h-3.5" /> Verified
              </span>
            ) : (
              <span className="text-amber-700 font-bold">Unverified</span>
            )}
          </div>
          {!emailVerified && (
            <button
              type="button"
              onClick={sendEmailVerify}
              className="px-3 py-1.5 rounded-lg bg-slate-900 text-white font-semibold cursor-pointer"
            >
              Send Verification Link
            </button>
          )}
        </div>

        <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 space-y-2">
          <div className="flex items-center justify-between">
            <span className="font-semibold flex items-center gap-1.5">
              <Phone className="w-4 h-4 text-brand-600" /> Phone OTP
            </span>
            {phoneVerified ? (
              <span className="inline-flex items-center gap-1 text-emerald-700 font-bold">
                <CheckCircle2 className="w-3.5 h-3.5" /> Verified
              </span>
            ) : (
              <span className="text-amber-700 font-bold">Unverified</span>
            )}
          </div>
          {!phoneVerified && (
            <div className="space-y-2">
              <div className="flex gap-2">
                <input
                  type="tel"
                  value={phoneInput}
                  onChange={(e) => setPhoneInput(e.target.value)}
                  placeholder="+919876543210"
                  className="flex-1 px-2.5 py-1.5 border border-slate-200 rounded-lg bg-white"
                />
                <button
                  type="button"
                  onClick={sendPhoneOtp}
                  className="px-3 py-1.5 rounded-lg bg-slate-900 text-white font-semibold cursor-pointer"
                >
                  Send OTP
                </button>
              </div>
              <div className="flex gap-2">
                <input
                  type="text"
                  maxLength={6}
                  value={otpInput}
                  onChange={(e) => setOtpInput(e.target.value)}
                  placeholder="6-digit OTP"
                  className="flex-1 px-2.5 py-1.5 border border-slate-200 rounded-lg bg-white"
                />
                <button
                  type="button"
                  onClick={confirmPhoneOtp}
                  className="px-3 py-1.5 rounded-lg bg-emerald-600 text-white font-semibold cursor-pointer"
                >
                  Verify
                </button>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Active Sessions */}
      <div className="space-y-2">
        <h4 className="text-xs font-bold text-slate-700 flex items-center gap-1.5">
          <Laptop className="w-4 h-4" /> Active Sessions ({sessions.length})
        </h4>
        {sessions.length === 0 ? (
          <p className="text-xs text-slate-500">No active refresh sessions.</p>
        ) : (
          <div className="space-y-1.5">
            {sessions.map((s) => (
              <div
                key={s.id}
                className="flex items-center justify-between gap-2 p-2.5 bg-slate-50 border border-slate-200 rounded-lg text-xs"
              >
                <div>
                  <div className="font-semibold text-slate-800">{s.device_name || 'Web Client'}</div>
                  <div className="text-[11px] text-slate-500">
                    IP: {s.ip_address || 'unknown'} • Started: {new Date(s.created_at).toLocaleString()}
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => revokeOne(s.id)}
                  className="px-2.5 py-1 rounded-lg bg-amber-50 hover:bg-amber-100 text-amber-800 border border-amber-200 font-semibold cursor-pointer"
                >
                  Revoke
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Hard Erasure */}
      <div className="pt-2 border-t border-slate-100">
        {!eraseOpen ? (
          <button
            type="button"
            onClick={() => setEraseOpen(true)}
            className="text-xs text-red-700 hover:text-red-800 font-semibold inline-flex items-center gap-1.5 cursor-pointer"
          >
            <ShieldAlert className="w-4 h-4" /> Permanently Erase Account Immediately (Password Required)
          </button>
        ) : (
          <form onSubmit={hardErase} className="p-3 bg-red-50 border border-red-200 rounded-xl space-y-2 text-xs">
            <p className="text-red-800 font-semibold">
              This permanently deletes your account, contacts, incidents, journeys, timers, and reports immediately.
            </p>
            <div className="flex gap-2">
              <input
                type="password"
                required
                value={erasePassword}
                onChange={(e) => setErasePassword(e.target.value)}
                placeholder="Confirm your password"
                className="flex-1 px-2.5 py-1.5 border border-red-300 rounded-lg bg-white"
              />
              <button
                type="submit"
                className="px-3 py-1.5 rounded-lg bg-red-700 hover:bg-red-800 text-white font-bold inline-flex items-center gap-1 cursor-pointer"
              >
                <Trash2 className="w-3.5 h-3.5" /> Erase Now
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
};
