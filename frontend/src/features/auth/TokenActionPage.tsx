import React, { useEffect, useState } from 'react';
import { AlertCircle, CheckCircle2, Lock } from 'lucide-react';
import { API_BASE_URL } from '../../config/api';

interface TokenActionPageProps {
  mode: 'verify-email' | 'reset-password';
  onDone: () => void;
}

export const TokenActionPage: React.FC<TokenActionPageProps> = ({ mode, onDone }) => {
  const token = new URLSearchParams(window.location.search).get('token') || '';
  const [newPassword, setNewPassword] = useState('');
  const [status, setStatus] = useState<'idle' | 'working' | 'success' | 'error'>('idle');
  const [message, setMessage] = useState('');

  useEffect(() => {
    if (mode !== 'verify-email') return;
    if (!token) {
      setStatus('error');
      setMessage('Missing verification token.');
      return;
    }
    setStatus('working');
    fetch(`${API_BASE_URL}/auth/verify-email/confirm`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ token }),
    })
      .then(async (res) => {
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || 'Verification failed.');
        setStatus('success');
        setMessage(`Email verified for ${data.email}.`);
      })
      .catch((err) => {
        setStatus('error');
        setMessage(err instanceof Error ? err.message : 'Verification failed.');
      });
  }, [mode, token]);

  const handleReset = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token) {
      setStatus('error');
      setMessage('Missing password reset token.');
      return;
    }
    setStatus('working');
    try {
      const res = await fetch(`${API_BASE_URL}/auth/password-reset/confirm`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ token, new_password: newPassword }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Password reset failed.');
      setStatus('success');
      setMessage(data.message || 'Password updated. All active sessions have been revoked.');
    } catch (err) {
      setStatus('error');
      setMessage(err instanceof Error ? err.message : 'Password reset failed.');
    }
  };

  return (
    <div className="max-w-md mx-auto w-full px-4 py-12">
      <div className="bg-white rounded-2xl border border-slate-200 shadow-sm p-6 space-y-4">
        <h2 className="text-lg font-bold text-slate-900">
          {mode === 'verify-email' ? 'Email Verification' : 'Set a New Password'}
        </h2>

        {status === 'success' && (
          <div className="p-3 bg-emerald-50 border border-emerald-200 rounded-xl text-xs text-emerald-800 flex items-start gap-2">
            <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" />
            <span>{message}</span>
          </div>
        )}

        {status === 'error' && (
          <div className="p-3 bg-red-50 border border-red-200 rounded-xl text-xs text-red-700 flex items-start gap-2">
            <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
            <span>{message}</span>
          </div>
        )}

        {mode === 'reset-password' && status !== 'success' && (
          <form onSubmit={handleReset} className="space-y-3">
            <div className="relative">
              <Lock className="w-4 h-4 absolute left-3 top-2.5 text-slate-400" />
              <input
                type="password"
                minLength={8}
                required
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                placeholder="New password (min 8 characters)"
                className="w-full pl-9 pr-3 py-2 bg-slate-50 border border-slate-200 rounded-lg text-sm"
              />
            </div>
            <button
              type="submit"
              disabled={status === 'working'}
              className="w-full py-2 bg-brand-600 hover:bg-brand-700 text-white rounded-lg text-xs font-semibold cursor-pointer disabled:opacity-60"
            >
              {status === 'working' ? 'Updating...' : 'Update Password & Sign Out Other Devices'}
            </button>
          </form>
        )}

        <button
          type="button"
          onClick={onDone}
          className="w-full py-2 bg-slate-900 text-white rounded-lg text-xs font-semibold cursor-pointer"
        >
          Back to SafeHer
        </button>
      </div>
    </div>
  );
};
