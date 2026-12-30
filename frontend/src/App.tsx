import React, { useState, useEffect } from 'react';
import { AuthProvider, useAuth } from './contexts/AuthContext';
import { AppHeader } from './components/layout/AppHeader';
import { EmergencyFooter } from './components/layout/EmergencyFooter';
import { HomePage } from './pages/HomePage';
import { AuthPage } from './pages/AuthPage';
import { ProfilePage } from './pages/ProfilePage';
import { EmergencyAckPage } from './pages/EmergencyAckPage';
import { ContactVerifyPage } from './pages/ContactVerifyPage';
import { SafePlacesPage } from './features/places/SafePlacesPage';
import { SafeRoutesPage } from './features/routes/SafeRoutesPage';
import { TrackingPage } from './features/tracking/TrackingPage';
import { SharedLocationPage } from './features/tracking/SharedLocationPage';
import { CommunityPage } from './features/community/CommunityPage';
import { ModerationQueuePage } from './features/community/ModerationQueuePage';
import { GuardianPage } from './features/guardian/GuardianPage';
import { AssistantPage } from './features/assistant/AssistantPage';
import { IncidentReportsPage } from './features/reports/IncidentReportsPage';
import { OrgDashboardPage } from './features/organization/OrgDashboardPage';
import { AdminDashboardPage } from './features/admin/AdminDashboardPage';
import { PlansPage } from './features/billing/PlansPage';
import { TokenActionPage } from './features/auth/TokenActionPage';

export const MainContent: React.FC = () => {
  const { sessionNotice, clearSessionNotice } = useAuth();
  const [currentView, setCurrentView] = useState<'home' | 'auth' | 'profile' | 'ack' | 'verify' | 'places' | 'routes' | 'community' | 'moderation' | 'guardian' | 'assistant' | 'reports' | 'org' | 'admin' | 'plans' | 'track' | 'shared' | 'verify-email' | 'reset-password'>('home');
  const [routeToken, setRouteToken] = useState<string>('');

  useEffect(() => {
    const path = window.location.pathname;
    if (path.startsWith('/emergency/ack/')) {
      const token = path.replace('/emergency/ack/', '');
      if (token) { setRouteToken(token); setCurrentView('ack'); }
    } else if (path.startsWith('/contact/verify/')) {
      const token = path.replace('/contact/verify/', '');
      if (token) { setRouteToken(token); setCurrentView('verify'); }
    } else if (path.startsWith('/shared/')) {
      const token = path.replace('/shared/', '');
      if (token) { setRouteToken(token); setCurrentView('shared'); }
    } else if (path === '/verify-email') {
      setCurrentView('verify-email');
    } else if (path === '/reset-password') {
      setCurrentView('reset-password');
    } else if (path === '/track' || window.location.search.includes('incident=')) {
      // Live tracking share link: /track?incident=<id>&token=<share_token>
      setCurrentView('track');
    }
  }, []);

  const handleNavigateHome = () => {
    window.history.pushState({}, '', '/');
    setCurrentView('home');
  };

  // Tracking & Shared pages are standalone (no header/footer — shared with contacts)
  if (currentView === 'track') {
    return <TrackingPage />;
  }
  if (currentView === 'shared') {
    return <SharedLocationPage token={routeToken} />;
  }

  return (
    <div className="min-h-screen flex flex-col bg-slate-50 text-slate-900 font-sans">
      <AppHeader
        environment="development"
        isMock={true}
        currentView={
          currentView === 'ack' || currentView === 'verify' || currentView === 'verify-email' || currentView === 'reset-password'
            ? 'home'
            : (currentView as 'home' | 'auth' | 'profile' | 'places' | 'routes' | 'community' | 'moderation' | 'guardian' | 'assistant' | 'reports' | 'org' | 'admin' | 'plans')
        }
        onNavigate={(view) => {
          window.history.pushState({}, '', '/');
          setCurrentView(view);
        }}
      />
      <div className="flex-1 flex flex-col">
        {sessionNotice && (
          <div className="bg-amber-50 border-b border-amber-200 px-4 py-2 text-xs text-amber-900 flex items-center justify-center gap-3">
            <span>{sessionNotice}</span>
            <button
              type="button"
              onClick={() => {
                clearSessionNotice();
                setCurrentView('auth');
              }}
              className="px-2.5 py-1 rounded-md bg-amber-600 hover:bg-amber-700 text-white font-semibold cursor-pointer"
            >
              Sign In
            </button>
          </div>
        )}
        {currentView === 'home' && <HomePage />}
        {currentView === 'auth' && <AuthPage onSuccess={() => setCurrentView('home')} />}
        {currentView === 'profile' && <ProfilePage />}
        {currentView === 'guardian' && <GuardianPage />}
        {currentView === 'assistant' && <AssistantPage onNavigate={(v) => setCurrentView(v)} />}
        {currentView === 'reports' && <IncidentReportsPage />}
        {currentView === 'org' && <OrgDashboardPage />}
        {currentView === 'admin' && <AdminDashboardPage />}
        {currentView === 'plans' && <PlansPage />}
        {currentView === 'places' && <SafePlacesPage />}
        {currentView === 'routes' && (
          <SafeRoutesPage onMonitorInGuardian={() => setCurrentView('guardian')} />
        )}
        {currentView === 'community' && <CommunityPage />}
        {currentView === 'moderation' && <ModerationQueuePage />}
        {currentView === 'ack' && (
          <EmergencyAckPage token={routeToken} onBack={handleNavigateHome} />
        )}
        {currentView === 'verify' && (
          <ContactVerifyPage token={routeToken} onBack={handleNavigateHome} />
        )}
        {currentView === 'verify-email' && (
          <TokenActionPage mode="verify-email" onDone={handleNavigateHome} />
        )}
        {currentView === 'reset-password' && (
          <TokenActionPage mode="reset-password" onDone={handleNavigateHome} />
        )}
      </div>
      <EmergencyFooter />
    </div>
  );
};

export const App: React.FC = () => {
  return (
    <AuthProvider>
      <MainContent />
    </AuthProvider>
  );
};

export default App;
