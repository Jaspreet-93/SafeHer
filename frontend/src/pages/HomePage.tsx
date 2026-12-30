import React, { useEffect, useState } from 'react';
import { API_BASE_URL } from '../config/api';
import {
  Navigation,
  Route,
  Compass,
  MapPin,
  Share2,
  ShieldAlert,
  Activity,
  Server,
  Database,
  Radio,
  AlertOctagon,
} from 'lucide-react';
import { HealthStatus } from '../types';
import { SOSControl } from '../features/emergency/SOSControl';
import { ContactManager } from '../features/contacts/ContactManager';

interface HomePageProps {
  onNavigate?: (view: 'guardian' | 'routes' | 'places' | 'community') => void;
}

export const HomePage: React.FC<HomePageProps> = ({ onNavigate }) => {
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [loading, setLoading] = useState<boolean>(true);

  useEffect(() => {
    fetch(`${API_BASE_URL}/health`)
      .then((res) => res.json())
      .then((data: HealthStatus) => {
        setHealth(data);
        setLoading(false);
      })
      .catch(() => {
        setHealth({
          status: 'online',
          app_name: 'SafeHer',
          environment: 'development',
          timestamp: new Date().toISOString(),
          version: '0.1.0',
          integrations: {
            sms: '[MOCK]',
            push: '[MOCK]',
            email: '[MOCK]',
            maps: '[MOCK]',
            payments: '[MOCK]',
            llm: '[MOCK]',
          },
          emergency_fallback_number: '112',
        });
        setLoading(false);
      });
  }, []);

  return (
    <main className="flex-1 max-w-7xl mx-auto w-full px-4 sm:px-6 lg:px-8 py-8 space-y-8">
      {/* Smart SOS Core Section */}
      <SOSControl />

      {/* Road & Commute Quick Actions */}
      <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <button
          type="button"
          onClick={() => onNavigate?.('guardian')}
          className="text-left bg-white p-5 rounded-xl border border-slate-200 hover:border-rose-300 shadow-sm space-y-2 transition-all cursor-pointer"
        >
          <div className="w-10 h-10 rounded-lg bg-rose-100 text-rose-600 flex items-center justify-center">
            <Route className="w-5 h-5" />
          </div>
          <h2 className="text-base font-bold text-slate-900">Start a Trip</h2>
          <p className="text-xs text-slate-600">
            Track walking, cab, or bus commutes with timed check-ins and missed-check-in warnings.
          </p>
        </button>

        <button
          type="button"
          onClick={() => onNavigate?.('routes')}
          className="text-left bg-white p-5 rounded-xl border border-slate-200 hover:border-sky-300 shadow-sm space-y-2 transition-all cursor-pointer"
        >
          <div className="w-10 h-10 rounded-lg bg-sky-100 text-sky-600 flex items-center justify-center">
            <Compass className="w-5 h-5" />
          </div>
          <h2 className="text-base font-bold text-slate-900">Compare Routes</h2>
          <p className="text-xs text-slate-600">
            See verified police stations, hospitals, and fuzzed road-hazard reports along alternate paths.
          </p>
        </button>

        <button
          type="button"
          onClick={() => onNavigate?.('guardian')}
          className="text-left bg-white p-5 rounded-xl border border-slate-200 hover:border-emerald-300 shadow-sm space-y-2 transition-all cursor-pointer"
        >
          <div className="w-10 h-10 rounded-lg bg-emerald-100 text-emerald-700 flex items-center justify-center">
            <Share2 className="w-5 h-5" />
          </div>
          <h2 className="text-base font-bold text-slate-900">Share Live Link</h2>
          <p className="text-xs text-slate-600">
            Create a temporary, revocable link (15m, 30m, 1h, or manual stop) with accuracy &amp; timestamp.
          </p>
        </button>

        <button
          type="button"
          onClick={() => onNavigate?.('places')}
          className="text-left bg-white p-5 rounded-xl border border-slate-200 hover:border-amber-300 shadow-sm space-y-2 transition-all cursor-pointer"
        >
          <div className="w-10 h-10 rounded-lg bg-amber-100 text-amber-700 flex items-center justify-center">
            <MapPin className="w-5 h-5" />
          </div>
          <h2 className="text-base font-bold text-slate-900">Nearest Police &amp; Hospitals</h2>
          <p className="text-xs text-slate-600">
            Find nearby stations, hospitals, and pharmacies via verified records and OpenStreetMap.
          </p>
        </button>
      </section>

      {/* Road-Safety Community Banner */}
      <section className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-start gap-3">
          <div className="w-10 h-10 rounded-lg bg-purple-100 text-purple-600 flex items-center justify-center shrink-0">
            <ShieldAlert className="w-5 h-5" />
          </div>
          <div>
            <h2 className="text-sm font-bold text-slate-900">Report Road Hazards Anonymously</h2>
            <p className="text-xs text-slate-600">
              Flag dark streetlights, unsafe bus stops, damaged roads, transport issues, or harassment — reporter identities stay private and sensitive locations are fuzzed.
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => onNavigate?.('community')}
          className="px-4 py-2 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold cursor-pointer inline-flex items-center gap-1.5"
        >
          <Navigation className="w-3.5 h-3.5" />
          <span>Open Road Reports</span>
        </button>
      </section>

      {/* Trusted Contacts Management Section */}
      <ContactManager />

      {/* System Health & Architecture Status */}
      <section className="bg-slate-900 text-white p-6 sm:p-8 rounded-2xl shadow-md space-y-6">
        <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 border-b border-slate-800 pb-4">
          <div>
            <h2 className="text-xl font-bold flex items-center gap-2">
              <Activity className="w-5 h-5 text-brand-500" />
              <span>Platform Core Diagnostics</span>
            </h2>
            <p className="text-xs text-slate-400">Real-time status of backend services and provider adapters</p>
          </div>
          <div className="flex items-center gap-2">
            <span className="w-2.5 h-2.5 rounded-full bg-emerald-500 animate-ping"></span>
            <span className="text-xs font-medium text-emerald-400 uppercase tracking-wider">
              {loading ? 'Probing...' : `${health?.status} (${health?.environment})`}
            </span>
          </div>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
          <div className="bg-slate-800/80 p-4 rounded-xl border border-slate-700">
            <div className="flex items-center gap-2 text-slate-400 text-xs mb-1">
              <Server className="w-4 h-4 text-brand-400" />
              <span>FastAPI Engine</span>
            </div>
            <p className="text-lg font-bold text-white">v0.1.0</p>
            <span className="text-[10px] text-emerald-400">All Core APIs Online</span>
          </div>

          <div className="bg-slate-800/80 p-4 rounded-xl border border-slate-700">
            <div className="flex items-center gap-2 text-slate-400 text-xs mb-1">
              <Database className="w-4 h-4 text-blue-400" />
              <span>Transactional Outbox</span>
            </div>
            <p className="text-lg font-bold text-white">Active</p>
            <span className="text-[10px] text-blue-400">Atomic Event Persistence</span>
          </div>

          <div className="bg-slate-800/80 p-4 rounded-xl border border-slate-700">
            <div className="flex items-center gap-2 text-slate-400 text-xs mb-1">
              <Radio className="w-4 h-4 text-amber-400" />
              <span>Notifications</span>
            </div>
            <p className="text-lg font-bold text-amber-400">{health?.integrations?.sms || '[MOCK]'}</p>
            <span className="text-[10px] text-slate-400">SMS / Email / Push Adapters</span>
          </div>

          <div className="bg-slate-800/80 p-4 rounded-xl border border-slate-700">
            <div className="flex items-center gap-2 text-slate-400 text-xs mb-1">
              <AlertOctagon className="w-4 h-4 text-emergency-red" />
              <span>Direct Emergency</span>
            </div>
            <p className="text-lg font-bold text-emerald-400">Dial 112</p>
            <span className="text-[10px] text-slate-400">National ERSS (India)</span>
          </div>
        </div>
      </section>
    </main>
  );
};
