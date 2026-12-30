import React, { useState } from 'react';
import { Navigation, PhoneCall, Route, Shield, Timer } from 'lucide-react';
import { JourneyGuardianPanel } from './JourneyGuardianPanel';
import { SafetyTimerPanel } from './SafetyTimerPanel';
import { LocationSharingPanel } from '../tracking/LocationSharingPanel';

export const GuardianPage: React.FC = () => {
  const [tab, setTab] = useState<'journey' | 'timer' | 'share'>('journey');

  return (
    <div className="min-h-screen bg-slate-900 text-white py-8 px-4">
      <div className="max-w-4xl mx-auto space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-black tracking-tight flex items-center gap-2">
              <Shield className="w-6 h-6 text-rose-400" />
              Journey Guardian &amp; Safety Timer
            </h1>
            <p className="text-xs text-slate-400 mt-1">
              Missed check-ins and expired timers are warning signals, not proof of danger. We prompt you first before notifying contacts.
            </p>
          </div>
          <a
            href="tel:112"
            className="px-4 py-2 rounded-xl bg-emergency-red hover:bg-emergency-red-dark text-white text-xs font-bold inline-flex items-center gap-2"
          >
            <PhoneCall className="w-4 h-4" /> Call 112
          </a>
        </div>

        <div className="flex gap-2 bg-slate-800/80 p-1 rounded-xl border border-slate-700 w-fit">
          <button
            type="button"
            onClick={() => setTab('journey')}
            className={`px-4 py-2 rounded-lg text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer ${
              tab === 'journey' ? 'bg-rose-600 text-white' : 'text-slate-300 hover:text-white'
            }`}
          >
            <Route className="w-4 h-4" /> Journey Guardian
          </button>
          <button
            type="button"
            onClick={() => setTab('timer')}
            className={`px-4 py-2 rounded-lg text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer ${
              tab === 'timer' ? 'bg-amber-500 text-slate-950' : 'text-slate-300 hover:text-white'
            }`}
          >
            <Timer className="w-4 h-4" /> Safety Timer
          </button>
          <button
            type="button"
            onClick={() => setTab('share')}
            className={`px-4 py-2 rounded-lg text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer ${
              tab === 'share' ? 'bg-emerald-600 text-white' : 'text-slate-300 hover:text-white'
            }`}
          >
            <Navigation className="w-4 h-4" /> Live Share
          </button>
        </div>

        {tab === 'journey' ? <JourneyGuardianPanel /> : tab === 'timer' ? <SafetyTimerPanel /> : <LocationSharingPanel />}
      </div>
    </div>
  );
};
