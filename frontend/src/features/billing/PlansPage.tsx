import React, { useCallback, useEffect, useState } from 'react';
import { CheckCircle2, CreditCard, Loader2, ShieldCheck } from 'lucide-react';
import { API_BASE_URL } from '../../config/api';
import { useAuth } from '../../contexts/AuthContext';

interface PlanInfo {
  code: 'free' | 'premium' | 'organization';
  name: string;
  price_inr_monthly: number;
  features: string[];
}

interface SubInfo {
  plan_code: string;
  status: string;
  cancel_at_period_end: boolean;
}

interface PaymentRow {
  id: string;
  plan_code: string;
  amount_paise: number;
  currency: string;
  status: string;
  is_mock: boolean;
  created_at: string;
}

export const PlansPage: React.FC = () => {
  const { token, isAuthenticated } = useAuth();
  const [plans, setPlans] = useState<PlanInfo[]>([]);
  const [sub, setSub] = useState<SubInfo | null>(null);
  const [history, setHistory] = useState<PaymentRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [notice, setNotice] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const pRes = await fetch(`${API_BASE_URL}/billing/plans`);
      if (pRes.ok) setPlans(await pRes.json());
      if (token && isAuthenticated) {
        const [sRes, hRes] = await Promise.all([
          fetch(`${API_BASE_URL}/billing/me`, { headers: { Authorization: `Bearer ${token}` } }),
          fetch(`${API_BASE_URL}/billing/history`, { headers: { Authorization: `Bearer ${token}` } }),
        ]);
        if (sRes.ok) setSub(await sRes.json());
        if (hRes.ok) setHistory(await hRes.json());
      }
    } finally {
      setLoading(false);
    }
  }, [token, isAuthenticated]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const startCheckout = async (planCode: 'premium' | 'organization') => {
    if (!token) {
      setNotice('Sign in first to start a [MOCK] checkout order.');
      return;
    }
    const res = await fetch(`${API_BASE_URL}/billing/checkout`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
      body: JSON.stringify({ plan_code: planCode }),
    });
    const body = await res.json().catch(() => ({}));
    if (res.ok) {
      setNotice(`[MOCK] Created order ${body.order_id} for ${planCode}. No real charge was made.`);
    } else {
      setNotice(body.message || 'Checkout failed.');
    }
  };

  const handleCancel = async () => {
    if (!token) return;
    await fetch(`${API_BASE_URL}/billing/cancel`, {
      method: 'POST',
      headers: { Authorization: `Bearer ${token}` },
    });
    setNotice('Subscription marked to cancel at period end. SOS & 112 remain free forever.');
    await loadData();
  };

  return (
    <div className="min-h-screen bg-slate-900 text-white py-8 px-4">
      <div className="max-w-5xl mx-auto space-y-6 text-xs">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h1 className="text-2xl font-black flex items-center gap-2">
              <CreditCard className="w-6 h-6 text-emerald-400" />
              Plans &amp; Subscriptions
            </h1>
            <p className="text-slate-400 mt-1">
              Payments run in <strong>[MOCK]</strong> Razorpay mode in development.
            </p>
          </div>
          <div className="px-3 py-2 rounded-xl bg-emerald-950/70 border border-emerald-600/50 text-emerald-200 flex items-center gap-2">
            <ShieldCheck className="w-4 h-4 shrink-0" />
            <span>SOS, 112 calling &amp; emergency alerts are ALWAYS free.</span>
          </div>
        </div>

        {notice && (
          <div className="p-3 rounded-xl bg-slate-800 border border-slate-600 text-slate-200">
            {notice}
          </div>
        )}

        {loading ? (
          <div className="py-12 flex justify-center">
            <Loader2 className="w-7 h-7 animate-spin text-emerald-400" />
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {plans.map((p) => {
              const isCurrent = sub?.plan_code === p.code;
              return (
                <div
                  key={p.code}
                  className={`rounded-2xl p-5 border flex flex-col justify-between space-y-4 ${
                    isCurrent
                      ? 'bg-emerald-950/40 border-emerald-500'
                      : 'bg-slate-800/70 border-slate-700'
                  }`}
                >
                  <div className="space-y-3">
                    <div className="flex items-center justify-between">
                      <h2 className="text-base font-black">{p.name}</h2>
                      {isCurrent && (
                        <span className="px-2 py-0.5 rounded-full bg-emerald-500/20 text-emerald-300 font-bold text-[10px] uppercase">
                          Current
                        </span>
                      )}
                    </div>
                    <div className="text-2xl font-black">
                      ₹{p.price_inr_monthly}
                      <span className="text-xs font-normal text-slate-400"> / month</span>
                    </div>
                    <ul className="space-y-1.5 text-slate-300">
                      {p.features.map((f) => (
                        <li key={f} className="flex gap-2">
                          <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0 mt-0.5" />
                          <span>{f}</span>
                        </li>
                      ))}
                    </ul>
                  </div>

                  {p.code === 'free' ? (
                    <div className="text-center py-2 text-slate-400 font-semibold">Included for everyone</div>
                  ) : isCurrent ? (
                    <button
                      type="button"
                      onClick={handleCancel}
                      className="w-full py-2.5 rounded-xl bg-slate-700 hover:bg-slate-600 font-bold cursor-pointer"
                    >
                      {sub?.cancel_at_period_end ? 'Cancels at period end' : 'Cancel Plan'}
                    </button>
                  ) : (
                    <button
                      type="button"
                      onClick={() => startCheckout(p.code as 'premium' | 'organization')}
                      className="w-full py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-bold cursor-pointer"
                    >
                      Select {p.name} [MOCK]
                    </button>
                  )}
                </div>
              );
            })}
          </div>
        )}

        {history.length > 0 && (
          <div className="bg-slate-800/70 border border-slate-700 rounded-2xl p-4 space-y-2">
            <h2 className="text-sm font-bold">Billing History</h2>
            {history.map((h) => (
              <div key={h.id} className="bg-slate-900/60 px-3 py-2 rounded-lg flex justify-between">
                <span>
                  {h.plan_code} · ₹{h.amount_paise / 100} {h.currency} ({h.status})
                  {h.is_mock ? ' [MOCK]' : ''}
                </span>
                <span className="text-slate-500">{new Date(h.created_at).toLocaleDateString()}</span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
