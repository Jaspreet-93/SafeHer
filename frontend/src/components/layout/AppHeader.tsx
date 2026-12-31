import React, { useState } from 'react';
import {
  Shield,
  PhoneCall,
  AlertTriangle,
  User,
  Home,
  LogIn,
  MapPin,
  ShieldAlert,
  ClipboardCheck,
  Route,
  Compass,
  Bot,
  FileLock2,
  Building2,
  Menu,
  X,
} from 'lucide-react';
import { useAuth } from '../../contexts/AuthContext';

export type NavView =
  | 'home'
  | 'auth'
  | 'profile'
  | 'places'
  | 'routes'
  | 'community'
  | 'moderation'
  | 'guardian'
  | 'assistant'
  | 'reports'
  | 'org'
  | 'admin';

interface AppHeaderProps {
  environment?: string;
  isMock?: boolean;
  currentView: NavView;
  onNavigate: (view: NavView) => void;
}

interface NavItem {
  id: NavView;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  activeClass: string;
  show: boolean;
}

export const AppHeader: React.FC<AppHeaderProps> = ({
  environment = 'development',
  isMock = true,
  currentView,
  onNavigate,
}) => {
  const { user, isAuthenticated } = useAuth();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const navItems: NavItem[] = [
    { id: 'home', label: 'Home', icon: Home, activeClass: 'bg-slate-100 text-slate-900', show: true },
    { id: 'guardian', label: 'Trip Guardian', icon: Route, activeClass: 'bg-rose-50 text-rose-700', show: true },
    { id: 'places', label: 'Safe Places', icon: MapPin, activeClass: 'bg-rose-50 text-rose-700', show: true },
    { id: 'routes', label: 'Routes', icon: Compass, activeClass: 'bg-sky-50 text-sky-700', show: true },
    { id: 'assistant', label: 'Assistant', icon: Bot, activeClass: 'bg-indigo-50 text-indigo-700', show: true },
    { id: 'community', label: 'Community', icon: ShieldAlert, activeClass: 'bg-amber-50 text-amber-800', show: true },
    {
      id: 'moderation',
      label: 'Moderation',
      icon: ClipboardCheck,
      activeClass: 'bg-indigo-50 text-indigo-700',
      show: user?.role === 'admin' || user?.role === 'coordinator',
    },
    {
      id: 'org',
      label: 'Org',
      icon: Building2,
      activeClass: 'bg-sky-50 text-sky-700',
      show: user?.role === 'admin' || user?.role === 'org_admin' || user?.role === 'coordinator',
    },
    {
      id: 'admin',
      label: 'Admin',
      icon: Shield,
      activeClass: 'bg-indigo-50 text-indigo-700',
      show: user?.role === 'admin',
    },
    {
      id: 'reports',
      label: 'My Reports',
      icon: FileLock2,
      activeClass: 'bg-emerald-50 text-emerald-700',
      show: isAuthenticated,
    },
  ];

  const visibleItems = navItems.filter((item) => item.show);

  const handleNav = (view: NavView) => {
    setMobileMenuOpen(false);
    onNavigate(view);
  };

  return (
    <header className="sticky top-0 z-50 bg-white/90 backdrop-blur-xl border-b border-slate-200/80 shadow-[0_1px_12px_-4px_rgba(15,23,42,0.08)]">
      {/* Dev & Mock Notification Banner */}
      {isMock && (
        <div className="bg-gradient-to-r from-amber-400 via-amber-300 to-amber-400 text-slate-950 px-3 sm:px-4 py-1 text-[10px] sm:text-[11px] font-semibold text-center flex items-center justify-center gap-1.5 border-b border-amber-500/30">
          <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
          <span className="truncate">DEV ENVIRONMENT: Some integrations (SMS, Push, Maps, Payments) run in [MOCK] mode.</span>
        </div>
      )}

      <div className="max-w-7xl mx-auto px-3 sm:px-6 lg:px-8 h-16 flex items-center justify-between gap-2 sm:gap-3">
        {/* Brand */}
        <button
          type="button"
          onClick={() => handleNav('home')}
          className="flex items-center gap-2.5 sm:gap-3 cursor-pointer shrink-0 group text-left"
        >
          <div className="w-9 h-9 sm:w-10 sm:h-10 rounded-2xl bg-gradient-to-br from-rose-500 via-brand-600 to-red-600 flex items-center justify-center text-white shadow-lg shadow-rose-500/25 group-hover:scale-105 transition-transform">
            <Shield className="w-5 h-5" />
          </div>
          <div>
            <div className="flex items-center gap-1.5 sm:gap-2">
              <span className="font-extrabold text-base sm:text-lg tracking-tight text-slate-900">SafeHer</span>
              <span className="text-[9px] uppercase font-bold tracking-wider px-1.5 sm:px-2 py-0.5 rounded-full bg-slate-100 text-slate-600 border border-slate-200/80 hidden xs:inline-block">
                {environment}
              </span>
            </div>
            <p className="text-[11px] text-slate-500 hidden xl:block leading-none mt-0.5">
              Road &amp; Travel Safety for Girls &amp; Women
            </p>
          </div>
        </button>

        {/* Laptop / Desktop Horizontal Nav (xl+ prevents clipping on 1024-1279px screens) */}
        <nav
          aria-label="Primary navigation"
          className="hidden xl:flex items-center gap-0.5 p-1 rounded-2xl bg-slate-100/70 border border-slate-200/60 whitespace-nowrap [&_button]:shrink-0 [&_a]:shrink-0"
        >
          {visibleItems
            .filter((item) => item.id !== 'admin')
            .map((item) => {
            const Icon = item.icon;
            const active = currentView === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => handleNav(item.id)}
                className={`px-2.5 py-2 rounded-xl text-xs font-semibold flex items-center gap-1.5 transition-colors cursor-pointer ${
                  active ? `${item.activeClass} shadow-sm` : 'text-slate-600 hover:text-slate-900 hover:bg-white/70'
                }`}
              >
                <Icon className="w-4 h-4" />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>

        {/* Right Controls (All Screen Sizes) */}
        <div className="flex items-center gap-1.5 sm:gap-2 shrink-0">
          {/* Always-visible Admin Panel shortcut for signed-in admins (every screen size) */}
          {user?.role === 'admin' && (
            <button
              type="button"
              onClick={() => handleNav('admin')}
              className={`flex px-2.5 py-2 rounded-xl text-xs font-bold items-center gap-1.5 border transition-colors cursor-pointer ${
                currentView === 'admin'
                  ? 'bg-indigo-600 border-indigo-700 text-white shadow-sm'
                  : 'bg-indigo-50 border-indigo-200 text-indigo-700 hover:bg-indigo-100'
              }`}
            >
              <Shield className="w-4 h-4" />
              <span>Admin</span>
            </button>
          )}

          {/* Desktop Account Button */}
          {isAuthenticated ? (
            <button
              type="button"
              onClick={() => handleNav('profile')}
              className={`hidden sm:flex px-2.5 py-2 rounded-xl text-xs font-semibold items-center gap-1.5 border transition-colors cursor-pointer ${
                currentView === 'profile'
                  ? 'bg-slate-100 border-slate-300 text-slate-900'
                  : 'bg-white border-slate-200 text-slate-700 hover:bg-slate-50'
              }`}
            >
              <User className="w-4 h-4 text-brand-600" />
              <span className="max-w-[110px] truncate">{user?.email?.split('@')[0]}</span>
            </button>
          ) : (
            <button
              type="button"
              onClick={() => handleNav('auth')}
              className={`hidden sm:flex px-2.5 py-2 rounded-xl text-xs font-semibold items-center gap-1.5 border transition-colors cursor-pointer ${
                currentView === 'auth'
                  ? 'bg-brand-50 border-brand-200 text-brand-700'
                  : 'bg-white border-slate-200 text-slate-700 hover:bg-slate-50'
              }`}
            >
              <LogIn className="w-4 h-4 text-brand-600" />
              <span>Sign In</span>
            </button>
          )}

          {/* Immediate 112 Call-to-Action (ALWAYS visible on mobile, tablet & laptop) */}
          <a
            href="tel:112"
            className="flex items-center gap-1.5 sm:gap-2 bg-emergency-red hover:bg-emergency-red-dark text-white text-xs sm:text-sm font-bold px-3 sm:px-4 py-2 rounded-xl shadow-sm transition-colors focus:ring-4 focus:ring-emergency-red/20 active:scale-95"
            aria-label="Direct dial national emergency number 112"
          >
            <PhoneCall className="w-4 h-4" />
            <span>Call 112</span>
          </a>

          {/* Mobile, Tablet & Compact Laptop Menu Button (< xl) */}
          <button
            type="button"
            onClick={() => setMobileMenuOpen((v) => !v)}
            aria-label={mobileMenuOpen ? 'Close navigation menu' : 'Open navigation menu'}
            aria-expanded={mobileMenuOpen}
            className="xl:hidden p-2 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 cursor-pointer"
          >
            {mobileMenuOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
          </button>
        </div>
      </div>

      {/* Responsive Mobile, Tablet & Compact Laptop Drawer */}
      {mobileMenuOpen && (
        <div className="xl:hidden border-t border-slate-200 bg-white px-3 sm:px-6 py-3 shadow-lg">
          <div className="max-w-7xl mx-auto grid grid-cols-2 sm:grid-cols-3 gap-2">
            {visibleItems
            .filter((item) => item.id !== 'admin')
            .map((item) => {
              const Icon = item.icon;
              const active = currentView === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => handleNav(item.id)}
                  className={`px-3 py-2.5 rounded-xl text-xs font-semibold flex items-center gap-2 border transition-colors cursor-pointer ${
                    active
                      ? `${item.activeClass} border-slate-300`
                      : 'bg-slate-50 border-slate-200/80 text-slate-700 hover:bg-slate-100'
                  }`}
                >
                  <Icon className="w-4 h-4 shrink-0" />
                  <span className="truncate">{item.label}</span>
                </button>
              );
            })}
            {isAuthenticated ? (
              <button
                type="button"
                onClick={() => handleNav('profile')}
                className="px-3 py-2.5 rounded-xl text-xs font-semibold flex items-center gap-2 border bg-slate-50 border-slate-200 text-slate-800 hover:bg-slate-100 cursor-pointer"
              >
                <User className="w-4 h-4 text-brand-600 shrink-0" />
                <span className="truncate">{user?.email?.split('@')[0]}</span>
              </button>
            ) : (
              <button
                type="button"
                onClick={() => handleNav('auth')}
                className="px-3 py-2.5 rounded-xl text-xs font-semibold flex items-center gap-2 border bg-brand-50 border-brand-200 text-brand-700 hover:bg-brand-100 cursor-pointer"
              >
                <LogIn className="w-4 h-4 shrink-0" />
                <span className="truncate">Sign In / Register</span>
              </button>
            )}
          </div>
        </div>
      )}
    </header>
  );
};
