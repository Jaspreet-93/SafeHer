import React, { useCallback, useEffect, useState } from 'react';
import { BarChart3 } from 'lucide-react';
import { API_BASE_URL } from '../../config/api';
import { useAuth } from '../../contexts/AuthContext';

interface Bucket {
  label: string;
  count: number | null;
  suppressed: boolean;
}

interface SafetyTrends {
  window_days: number;
  cohort_floor: number;
  sos_total: number | null;
  sos_suppressed: boolean;
  journeys_total: number | null;
  journeys_suppressed: boolean;
  verified_reports_by_category: Bucket[];
  sos_by_time_window: Bucket[];
  disclaimer: string;
}

export const SafetyAnalyticsPanel: React.FC = () => {
  const { token } = useAuth();
  const [windowDays, setWindowDays] = useState(30);
  const [trends, setTrends] = useState<SafetyTrends | null>(null);

  const load = useCallback(async () => {
    if (!token) return;
    const res = await fetch(`${API_BASE_URL}/analytics/safety-trends?window_days=${windowDays}`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    if (res.ok) setTrends(await res.json());
  }, [token, windowDays]);

  useEffect(() => {
    load();
  }, [load]);

  const formatCount = (count: number | null, suppressed: boolean, floor: number) =>
    suppressed || count === null ? `Suppressed (n < ${floor})` : String(count);

  return (
    <div className="bg-slate-800/70 border border-slate-700 rounded-2xl p-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-sm font-bold flex items-center gap-2">
          <BarChart3 className="w-4 h-4 text-teal-400" /> Aggregate Safety Trends (Cohort Floor ≥ 5)
        </h2>
        <select
          value={windowDays}
          onChange={(e) => setWindowDays(Number(e.target.value))}
          className="bg-slate-900 border border-slate-700 rounded-lg px-2 py-1 text-[11px]"
        >
          <option value={7}>Last 7 days</option>
          <option value={30}>Last 30 days</option>
          <option value={90}>Last 90 days</option>
        </select>
      </div>

      {trends && (
        <>
          <div className="grid grid-cols-2 gap-2 text-[11px]">
            <div className="bg-slate-900/60 p-2.5 rounded-lg">
              <div className="text-slate-400">SOS Incidents</div>
              <div className="font-bold">{formatCount(trends.sos_total, trends.sos_suppressed, trends.cohort_floor)}</div>
            </div>
            <div className="bg-slate-900/60 p-2.5 rounded-lg">
              <div className="text-slate-400">Journeys Started</div>
              <div className="font-bold">{formatCount(trends.journeys_total, trends.journeys_suppressed, trends.cohort_floor)}</div>
            </div>
          </div>

          <div className="space-y-1">
            <h3 className="text-[11px] font-bold text-slate-300">SOS by Time Window</h3>
            {trends.sos_by_time_window.map((b) => (
              <div key={b.label} className="flex justify-between bg-slate-900/60 px-3 py-1.5 rounded text-[11px]">
                <span>{b.label}</span>
                <span className={b.suppressed ? 'text-amber-300 italic' : 'font-bold'}>
                  {formatCount(b.count, b.suppressed, trends.cohort_floor)}
                </span>
              </div>
            ))}
          </div>

          {trends.verified_reports_by_category.length > 0 && (
            <div className="space-y-1">
              <h3 className="text-[11px] font-bold text-slate-300">Verified Reports by Category</h3>
              {trends.verified_reports_by_category.map((b) => (
                <div key={b.label} className="flex justify-between bg-slate-900/60 px-3 py-1.5 rounded text-[11px]">
                  <span className="capitalize">{b.label.replace(/_/g, ' ')}</span>
                  <span className={b.suppressed ? 'text-amber-300 italic' : 'font-bold'}>
                    {formatCount(b.count, b.suppressed, trends.cohort_floor)}
                  </span>
                </div>
              ))}
            </div>
          )}

          <p className="text-[10px] text-slate-400">{trends.disclaimer}</p>
        </>
      )}
    </div>
  );
};
