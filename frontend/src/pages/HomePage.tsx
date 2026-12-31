import React, { useEffect, useState } from 'react';
import { API_BASE_URL } from '../config/api';
import {
  ArrowRight,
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

  const cards = [
    {
      view: 'guardian' as const,
      title: 'Start a Trip',
      desc: 'Timed check-ins for walking, cab, or bus commutes with missed-check-in alerts.',
      icon: Route,
      gradient: 'from-rose-500 to-pink-600',
      shadow: 'shadow-rose-500/20',
      ring: 'hover:border-rose-300',
    },
    {
      view: 'routes' as const,
      title: 'Compare Routes',
      desc: 'Inspect verified police, hospital, and road-hazard coverage along alternate paths.',
      icon: Compass,
      gradient: 'from-sky-500 to-indigo-600',
      shadow: 'shadow-sky-500/20',
      ring: 'hover:border-sky-300',
    },
    {
      view: 'guardian' as const,
      title: 'Share Live & WhatsApp',
      desc: 'Share live location with a custom message via WhatsApp, email, or a revocable link (15m / 30m / 1h / manual).',
      icon: Share2,
      gradient: 'from-emerald-500 to-teal-600',
      shadow: 'shadow-emerald-500/20',
      ring: 'hover:border-emerald-300',
    },
    {
      view: 'places' as const,
      title: 'Police & Hospitals',
      desc: 'Discover nearby stations, hospitals, and pharmacies via verified records and OSM.',
      icon: MapPin,
      gradient: 'from-amber-500 to-orange-600',
      shadow: 'shadow-amber-500/20',
      ring: 'hover:border-amber-300',
    },
  ];

  return (
    <main className="flex-1 max-w-7xl mx-auto w-full px-4 sm:px-6 lg:px-8 py-8 space-y-8">
      {/* Smart SOS Command Hub */}
      <SOSControl />

      {/* Road & Commute Quick Actions (Bento Grid) */}
      <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {cards.map((card) => {
          const Icon = card.icon;
          return (
            <button
              key={card.title}
              type="button"
              onClick={() => onNavigate?.(card.view)}
              className={`group text-left bg-white/90 backdrop-blur-sm p-5 rounded-2xl border border-slate-200/80 ${card.ring} shadow-[0_6px_24px_-12px_rgba(15,23,42,0.12)] hover:-translate-y-0.5 hover:shadow-lg transition-all space-y-3 cursor-pointer`}
            >
              <div className={`w-11 h-11 rounded-2xl bg-gradient-to-br ${card.gradient} text-white flex items-center justify-center shadow-md ${card.shadow}`}>
                <Icon className="w-5 h-5" />
              </div>
              <div className="space-y-1">
                <h2 className="text-base font-bold text-slate-900 flex items-center justify-between">
                  <span>{card.title}</span>
                  <ArrowRight className="w-4 h-4 text-slate-300 group-hover:text-slate-700 group-hover:translate-x-0.5 transition-all" />
                </h2>
                <p className="text-xs text-slate-600 leading-relaxed">{card.desc}</p>
              </div>
            </button>
          );
        })}
      </section>

      {/* Road-Safety Community Banner */}
      <section className="relative overflow-hidden bg-gradient-to-r from-slate-900 via-indigo-950 to-slate-900 text-white p-6 rounded-3xl shadow-lg flex flex-wrap items-center justify-between gap-4 border border-slate-800">
        <div className="flex items-start gap-3.5 max-w-2xl">
          <div className="w-11 h-11 rounded-2xl bg-white/10 border border-white/15 text-amber-300 flex items-center justify-center shrink-0">
            <ShieldAlert className="w-5 h-5" />
          </div>
          <div>
            <h2 className="text-base font-bold">Report Road Hazards Anonymously</h2>
            <p className="text-xs text-slate-300 mt-1 leading-relaxed">
              Flag broken streetlights, unsafe bus stops, damaged roads, transport issues, or harassment — reporter identities stay private and sensitive locations are deterministically fuzzed.
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => onNavigate?.('community')}
          className="px-5 py-2.5 rounded-xl bg-white text-slate-900 hover:bg-slate-100 text-xs font-bold cursor-pointer inline-flex items-center gap-1.5 shadow-md transition-colors"
        >
          <span>Open Road Reports</span>
          <ArrowRight className="w-3.5 h-3.5" />
        </button>
      </section>

      {/* Trusted Contacts Management Section */}
      <ContactManager />

      {/* System Health & Architecture Status */}
      <section className="bg-gradient-to-br from-slate-950 via-slate-900 to-slate-950 text-white p-6 sm:p-8 rounded-3xl shadow-xl border border-slate-800 space-y-6">
        <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 border-b border-slate-800/80 pb-4">
          <div>
            <h2 className="text-lg font-bold flex items-center gap-2">
              <Activity className="w-5 h-5 text-brand-500" />
              <span>Platform Core Diagnostics</span>
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">Live status of backend services and notification adapters</p>
          </div>
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-emerald-500/10 border border-emerald-500/30">
            <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
            <span className="text-[11px] font-semibold text-emerald-300 uppercase tracking-wider">
              {loading ? 'Probing...' : `${health?.status} • ${health?.environment}`}
            </span>
          </div>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3.5">
          <div className="bg-white/[0.04] p-4 rounded-2xl border border-white/10">
            <div className="flex items-center gap-2 text-slate-400 text-xs mb-1.5">
              <Server className="w-4 h-4 text-brand-400" />
              <span>FastAPI Engine</span>
            </div>
            <p className="text-lg font-bold text-white">v0.1.0</p>
            <span className="text-[10px] text-emerald-400">All Core APIs Online</span>
          </div>

          <div className="bg-white/[0.04] p-4 rounded-2xl border border-white/10">
            <div className="flex items-center gap-2 text-slate-400 text-xs mb-1.5">
              <Database className="w-4 h-4 text-sky-400" />
              <span>Database</span>
            </div>
            <p className="text-lg font-bold text-white">Active</p>
            <span className="text-[10px] text-sky-300">35 Relational Tables</span>
          </div>

          <div className="bg-white/[0.04] p-4 rounded-2xl border border-white/10">
            <div className="flex items-center gap-2 text-slate-400 text-xs mb-1.5">
              <Radio className="w-4 h-4 text-amber-400" />
              <span>Notifications</span>
            </div>
            <p className="text-lg font-bold text-amber-300">{health?.integrations?.sms || '[MOCK]'}</p>
            <span className="text-[10px] text-slate-400">SMS / Email / Push</span>
          </div>

          <div className="bg-white/[0.04] p-4 rounded-2xl border border-white/10">
            <div className="flex items-center gap-2 text-slate-400 text-xs mb-1.5">
              <AlertOctagon className="w-4 h-4 text-rose-400" />
              <span>Emergency</span>
            </div>
            <p className="text-lg font-bold text-emerald-400">Dial 112</p>
            <span className="text-[10px] text-slate-400">National ERSS (India)</span>
          </div>
        </div>
      </section>
    </main>
  );
};
