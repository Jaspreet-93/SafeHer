import React from 'react';
import { Shield, PhoneCall, AlertTriangle, User, Home, LogIn, MapPin, ShieldAlert, ClipboardCheck, Route, Compass, Bot, FileLock2, Building2, CreditCard } from 'lucide-react';
import { useAuth } from '../../contexts/AuthContext';

interface AppHeaderProps {
  environment?: string;
  isMock?: boolean;
  currentView: 'home' | 'auth' | 'profile' | 'places' | 'routes' | 'community' | 'moderation' | 'guardian' | 'assistant' | 'reports' | 'org' | 'admin' | 'plans';
  onNavigate: (view: 'home' | 'auth' | 'profile' | 'places' | 'routes' | 'community' | 'moderation' | 'guardian' | 'assistant' | 'reports' | 'org' | 'admin' | 'plans') => void;
}

export const AppHeader: React.FC<AppHeaderProps> = ({
  environment = 'development',
  isMock = true,
  currentView,
  onNavigate,
}) => {
  const { user, isAuthenticated } = useAuth();

  return (
    <header className="sticky top-0 z-50 bg-white/95 backdrop-blur-md border-b border-slate-200 shadow-sm">
      {/* Dev & Mock Notification Banner (Mandatory Rule 5 Compliance) */}
      {isMock && (
        <div className="bg-amber-500 text-slate-950 px-4 py-1 text-xs font-semibold text-center flex items-center justify-center gap-2">
          <AlertTriangle className="w-3.5 h-3.5" />
          <span>DEV ENVIRONMENT: Integrations (SMS, Push, Maps, Payments) running in [MOCK] mode.</span>
        </div>
      )}

      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between">
        <div
          onClick={() => onNavigate('home')}
          className="flex items-center gap-3 cursor-pointer"
        >
          <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-brand-600 to-emergency-red flex items-center justify-center text-white shadow-md">
            <Shield className="w-6 h-6" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="font-bold text-xl tracking-tight text-slate-900">SafeHer</span>
              <span className="text-[10px] uppercase font-bold tracking-wider px-2 py-0.5 rounded-full bg-slate-100 text-slate-600 border border-slate-200">
                {environment}
              </span>
            </div>
            <p className="text-xs text-slate-500 hidden sm:block">Privacy-First Women Safety Platform</p>
          </div>
        </div>

        {/* Navigation & Actions */}
        <div className="flex items-center gap-1 overflow-x-auto whitespace-nowrap [&_button]:shrink-0 [&_a]:shrink-0">
          <button
            type="button"
            onClick={() => onNavigate('home')}
            className={`p-2 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-colors ${
              currentView === 'home'
                ? 'bg-slate-100 text-slate-900'
                : 'text-slate-600 hover:text-slate-900 hover:bg-slate-50'
            }`}
          >
            <Home className="w-4 h-4" />
            <span className="hidden sm:inline">Home</span>
          </button>

          <button
            type="button"
            onClick={() => onNavigate('guardian')}
            className={`p-2 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-colors ${
              currentView === 'guardian'
                ? 'bg-rose-50 text-rose-700'
                : 'text-slate-600 hover:text-slate-900 hover:bg-slate-50'
            }`}
          >
            <Route className="w-4 h-4" />
            <span className="hidden sm:inline">Guardian</span>
          </button>

          <button
            type="button"
            onClick={() => onNavigate('places')}
            className={`p-2 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-colors ${
              currentView === 'places'
                ? 'bg-rose-50 text-rose-700'
                : 'text-slate-600 hover:text-slate-900 hover:bg-slate-50'
            }`}
          >
            <MapPin className="w-4 h-4" />
            <span className="hidden sm:inline">Safe Places</span>
          </button>

          <button
            type="button"
            onClick={() => onNavigate('routes')}
            className={`p-2 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-colors ${
              currentView === 'routes'
                ? 'bg-sky-50 text-sky-700'
                : 'text-slate-600 hover:text-slate-900 hover:bg-slate-50'
            }`}
          >
            <Compass className="w-4 h-4" />
            <span className="hidden sm:inline">Routes</span>
          </button>

          <button
            type="button"
            onClick={() => onNavigate('assistant')}
            className={`p-2 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-colors ${
              currentView === 'assistant'
                ? 'bg-indigo-50 text-indigo-700'
                : 'text-slate-600 hover:text-slate-900 hover:bg-slate-50'
            }`}
          >
            <Bot className="w-4 h-4" />
            <span className="hidden sm:inline">Assistant</span>
          </button>

          <button
            type="button"
            onClick={() => onNavigate('community')}
            className={`p-2 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-colors ${
              currentView === 'community'
                ? 'bg-amber-50 text-amber-800'
                : 'text-slate-600 hover:text-slate-900 hover:bg-slate-50'
            }`}
          >
            <ShieldAlert className="w-4 h-4" />
            <span className="hidden sm:inline">Community</span>
          </button>

          {(user?.role === 'admin' || user?.role === 'coordinator') && (
            <button
              type="button"
              onClick={() => onNavigate('moderation')}
              className={`p-2 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-colors ${
                currentView === 'moderation'
                  ? 'bg-indigo-50 text-indigo-700'
                  : 'text-slate-600 hover:text-slate-900 hover:bg-slate-50'
              }`}
            >
              <ClipboardCheck className="w-4 h-4" />
              <span className="hidden sm:inline">Moderation</span>
            </button>
          )}

          <button
            type="button"
            onClick={() => onNavigate('plans')}
            className={`p-2 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-colors ${
              currentView === 'plans'
                ? 'bg-emerald-50 text-emerald-700'
                : 'text-slate-600 hover:text-slate-900 hover:bg-slate-50'
            }`}
          >
            <CreditCard className="w-4 h-4" />
            <span className="hidden sm:inline">Plans</span>
          </button>

          {isAuthenticated && (
            <button
              type="button"
              onClick={() => onNavigate('org')}
              className={`p-2 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-colors ${
                currentView === 'org'
                  ? 'bg-sky-50 text-sky-700'
                  : 'text-slate-600 hover:text-slate-900 hover:bg-slate-50'
              }`}
            >
              <Building2 className="w-4 h-4" />
              <span className="hidden sm:inline">Org</span>
            </button>
          )}

          {user?.role === 'admin' && (
            <button
              type="button"
              onClick={() => onNavigate('admin')}
              className={`p-2 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-colors ${
                currentView === 'admin'
                  ? 'bg-indigo-50 text-indigo-700'
                  : 'text-slate-600 hover:text-slate-900 hover:bg-slate-50'
              }`}
            >
              <Shield className="w-4 h-4" />
              <span className="hidden sm:inline">Admin</span>
            </button>
          )}

          {isAuthenticated && (
            <button
              type="button"
              onClick={() => onNavigate('reports')}
              className={`p-2 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-colors ${
                currentView === 'reports'
                  ? 'bg-emerald-50 text-emerald-700'
                  : 'text-slate-600 hover:text-slate-900 hover:bg-slate-50'
              }`}
            >
              <FileLock2 className="w-4 h-4" />
              <span className="hidden sm:inline">My Reports</span>
            </button>
          )}

          {isAuthenticated ? (
            <button
              type="button"
              onClick={() => onNavigate('profile')}
              className={`p-2 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-colors ${
                currentView === 'profile'
                  ? 'bg-slate-100 text-slate-900'
                  : 'text-slate-600 hover:text-slate-900 hover:bg-slate-50'
              }`}
            >
              <User className="w-4 h-4 text-brand-600" />
              <span className="hidden sm:inline">{user?.email?.split('@')[0]}</span>
            </button>
          ) : (
            <button
              type="button"
              onClick={() => onNavigate('auth')}
              className={`p-2 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-colors ${
                currentView === 'auth'
                  ? 'bg-brand-50 text-brand-700'
                  : 'text-slate-600 hover:text-slate-900 hover:bg-slate-50'
              }`}
            >
              <LogIn className="w-4 h-4 text-brand-600" />
              <span className="hidden sm:inline">Sign In / Register</span>
            </button>
          )}

          {/* Immediate 112 Call-to-Action (Always visible) */}
          <a
            href="tel:112"
            className="flex items-center gap-2 bg-emergency-red hover:bg-emergency-red-dark text-white text-sm font-bold px-4 py-2 rounded-lg shadow-sm transition-colors focus:ring-4 focus:ring-emergency-red/20 active:scale-95"
            aria-label="Direct dial national emergency number 112"
          >
            <PhoneCall className="w-4 h-4 animate-bounce" />
            <span>Call 112</span>
          </a>
        </div>
      </div>
    </header>
  );
};
