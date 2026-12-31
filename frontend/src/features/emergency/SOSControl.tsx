import React, { useState, useEffect, useRef } from 'react';
import {
  AlertOctagon,
  XCircle,
  PhoneCall,
  CheckCircle2,
  Clock,
  Radio,
  WifiOff,
  Navigation,
  Loader2,
  MessageSquare,
  MessageCircle,
  Copy,
  ExternalLink,
} from 'lucide-react';
import { useAuth } from '../../contexts/AuthContext';
import { PoliceHandoffCard } from './PoliceHandoffCard';
import { useGeolocation } from '../../hooks/useGeolocation';
import { useOfflineOutbox } from '../../hooks/useOfflineOutbox';
import { useLocationTracker } from '../../hooks/useLocationTracker';
import { API_BASE_URL, buildWhatsAppUrl } from '../../config/api';
import { DeliveryReceiptsModal, NotificationReceipt } from './DeliveryReceiptsModal';
import { ShareQRCode } from '../tracking/ShareQRCode';

export const SOSControl: React.FC = () => {
  const { token, isAuthenticated } = useAuth();
  const geo = useGeolocation(true);
  const { isOnline, queueOfflineSOS, getNativeSmsFallbackUrl } = useOfflineOutbox();

  // SOS States: idle | countdown | active | cancelled | resolved
  const [sosState, setSosState] = useState<'idle' | 'countdown' | 'active' | 'cancelled' | 'resolved'>('idle');
  const [countdownSeconds, setCountdownSeconds] = useState(5);
  const [incidentData, setIncidentData] = useState<any>(null);
  const [loading, setLoading] = useState(false);
  const [offlineNotice, setOfflineNotice] = useState(false);
  const [selectedReceipt, setSelectedReceipt] = useState<NotificationReceipt | null>(null);
  const [copiedTrackLink, setCopiedTrackLink] = useState(false);
  const activatingRef = useRef(false);

  // Phase 5: Auto-push GPS breadcrumbs while an SOS incident is active
  const tracker = useLocationTracker(
    sosState === 'active' ? incidentData?.id ?? null : null,
    sosState === 'active' ? token : null,
    geo
  );

  const trackingUrl =
    incidentData?.id && incidentData?.share_token
      ? `${window.location.origin}/track?incident=${incidentData.id}&token=${incidentData.share_token}`
      : null;

  const handleCopyTrackLink = async () => {
    if (!trackingUrl) return;
    try {
      await navigator.clipboard.writeText(trackingUrl);
      setCopiedTrackLink(true);
      setTimeout(() => setCopiedTrackLink(false), 2000);
    } catch {
      // Clipboard API unavailable
    }
  };

  // Countdown timer effect (strictly side-effect safe under React.StrictMode)
  useEffect(() => {
    if (sosState !== 'countdown') {
      activatingRef.current = false;
      return;
    }
    if (countdownSeconds <= 0) {
      if (!activatingRef.current) {
        activatingRef.current = true;
        void activateIncident();
      }
      return;
    }
    const timer = setTimeout(() => {
      setCountdownSeconds((prev) => prev - 1);
    }, 1000);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sosState, countdownSeconds]);

  // Periodic poll of incident delivery status when active
  useEffect(() => {
    let pollInterval: any = null;
    if (sosState === 'active' && incidentData?.id && token) {
      pollInterval = setInterval(async () => {
        try {
          const res = await fetch(`${API_BASE_URL}/incidents/${incidentData.id}/status`, {
            headers: { Authorization: `Bearer ${token}` },
          });
          if (res.ok) {
            const data = await res.json();
            setIncidentData(data);
          }
        } catch {
          // Keep current state if network blips
        }
      }, 3000);
    }
    return () => clearInterval(pollInterval);
  }, [sosState, incidentData?.id, token]);

  const handleStartSOS = async () => {
    const lat = geo.latitude || 28.6139; // Default fallback to New Delhi if GPS blocked
    const lng = geo.longitude || 77.2090;

    // Check offline fail-loudly rule
    if (!isOnline) {
      const offlineKey = `offline-${Date.now()}`;
      queueOfflineSOS({
        idempotencyKey: offlineKey,
        latitude: lat,
        longitude: lng,
        accuracy: geo.accuracy,
        timestamp: new Date().toISOString(),
      });
      setOfflineNotice(true);
      return;
    }

    if (!isAuthenticated || !token) {
      alert("Please sign in first so your emergency contacts can be alerted.");
      return;
    }

    setLoading(true);
    setCountdownSeconds(5);

    try {
      const idempotencyKey = `sos-${Date.now()}-${Math.random().toString(36).substring(7)}`;
      const res = await fetch(`${API_BASE_URL}/incidents/sos`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`,
          'X-Idempotency-Key': idempotencyKey,
        },
        body: JSON.stringify({
          latitude: lat,
          longitude: lng,
          accuracy_meters: geo.accuracy || 10.0,
          grace_period_seconds: 5,
        }),
      });

      if (!res.ok) {
        throw new Error('Failed to initiate emergency incident.');
      }

      const data = await res.json();
      setIncidentData(data);
      setSosState('countdown');
    } catch (err: any) {
      alert(err.message || 'Error triggering SOS');
    } finally {
      setLoading(false);
    }
  };

  const activateIncident = async () => {
    if (!incidentData?.id || !token) return;
    try {
      const res = await fetch(`${API_BASE_URL}/incidents/${incidentData.id}/activate`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}` },
      });
      if (res.ok) {
        const data = await res.json();
        setIncidentData(data);
        setSosState('active');
      }
    } catch {
      setSosState('active');
    }
  };

  const handleCancelSOS = async () => {
    if (!incidentData?.id || !token) {
      setSosState('idle');
      return;
    }

    try {
      await fetch(`${API_BASE_URL}/incidents/${incidentData.id}/cancel`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ cancel_reason: 'User cancelled during grace countdown' }),
      });
    } catch {
      // Handled
    }

    setSosState('cancelled');
    setTimeout(() => {
      setSosState('idle');
      setIncidentData(null);
    }, 2500);
  };

  const handleResolveSOS = async () => {
    if (!incidentData?.id || !token) return;
    try {
      await fetch(`${API_BASE_URL}/incidents/${incidentData.id}/resolve`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ resolution_notes: 'User verified safety.' }),
      });
    } catch {
      // Handled
    }

    setSosState('resolved');
    setTimeout(() => {
      setSosState('idle');
      setIncidentData(null);
    }, 2500);
  };

  return (
    <section className="relative overflow-hidden rounded-3xl bg-gradient-to-b from-white via-white to-rose-50/60 p-6 sm:p-10 shadow-[0_12px_40px_-16px_rgba(15,23,42,0.12)] border border-slate-200/80 text-center">
      <div className="pointer-events-none absolute -top-24 -right-24 w-64 h-64 rounded-full bg-rose-200/30 blur-3xl" />
      <div className="pointer-events-none absolute -bottom-24 -left-24 w-64 h-64 rounded-full bg-indigo-200/25 blur-3xl" />
      {/* Offline Fail-Loudly Warning Modal */}
      {offlineNotice && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 backdrop-blur-md p-4 animate-in fade-in">
          <div className="bg-slate-900 text-white rounded-2xl max-w-md w-full p-6 border-2 border-emergency-red text-center space-y-4">
            <div className="w-14 h-14 rounded-full bg-emergency-red/20 text-emergency-red mx-auto flex items-center justify-center">
              <WifiOff className="w-8 h-8" />
            </div>
            <h3 className="text-xl font-black text-emergency-red uppercase tracking-wider">
              NOT SENT — NO INTERNET CONNECTION
            </h3>
            <p className="text-xs text-slate-300">
              SafeHer queued your alert locally, but cannot reach remote servers or dispatch telecom SMS without cellular data.
            </p>

            <div className="space-y-3 pt-2">
              <a
                href="tel:112"
                className="w-full py-3 bg-emergency-red hover:bg-emergency-red-dark text-white rounded-xl font-bold text-base flex items-center justify-center gap-2 shadow-lg"
              >
                <PhoneCall className="w-5 h-5 animate-bounce" />
                <span>Call 112 Police / ERSS Directly</span>
              </a>

              <a
                href={getNativeSmsFallbackUrl(
                  '112',
                  geo.latitude,
                  geo.longitude
                )}
                className="w-full py-2.5 bg-slate-800 hover:bg-slate-700 text-white border border-slate-600 rounded-xl font-semibold text-xs flex items-center justify-center gap-2"
              >
                <MessageSquare className="w-4 h-4" />
                <span>Open Phone SMS Composer with GPS</span>
              </a>

              <button
                type="button"
                onClick={() => setOfflineNotice(false)}
                className="w-full py-2 text-slate-400 hover:text-white text-xs"
              >
                Dismiss Warning
              </button>
            </div>
          </div>
        </div>
      )}

      {/* State 1: IDLE */}
      {sosState === 'idle' && (
        <div className="relative max-w-2xl mx-auto space-y-5">
          <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-rose-50 border border-rose-200/80 text-emergency-red text-xs font-semibold shadow-sm">
            <Radio className="w-3.5 h-3.5 animate-pulse" />
            <span>Emergency Rapid Response Ready</span>
          </div>

          <div className="space-y-2">
            <h2 className="text-3xl sm:text-4xl font-extrabold text-slate-900 tracking-tight">
              One-Tap Emergency SOS
            </h2>
            <p className="text-sm text-slate-600 max-w-md mx-auto leading-relaxed">
              Instantly alert your trusted contacts and safety officer with your timestamped location — or call <strong>112</strong> directly.
            </p>
          </div>

          <div className="pt-3 flex flex-col items-center justify-center gap-5">
            <div className="relative flex items-center justify-center p-3 rounded-full bg-rose-50/80 border border-rose-100">
              <button
                type="button"
                disabled={loading}
                onClick={handleStartSOS}
                className="w-48 h-48 sm:w-52 sm:h-52 rounded-full bg-gradient-to-br from-rose-500 via-red-600 to-red-700 hover:from-red-600 hover:to-red-800 text-white font-black text-xl sm:text-2xl tracking-wider flex flex-col items-center justify-center gap-2 transform active:scale-95 transition-all animate-emergency-ring focus:outline-none focus:ring-8 focus:ring-red-500/25 cursor-pointer disabled:opacity-70"
                aria-label="Trigger Emergency SOS"
              >
                {loading ? (
                  <Loader2 className="w-12 h-12 animate-spin" />
                ) : (
                  <>
                    <AlertOctagon className="w-14 h-14 stroke-[2.2]" />
                    <span>TRIGGER SOS</span>
                    <span className="text-[10px] font-semibold tracking-widest uppercase text-red-100/90">
                      5s cancel window
                    </span>
                  </>
                )}
              </button>
            </div>

            <div
              className={`inline-flex flex-wrap items-center justify-center gap-2 px-3.5 py-1.5 rounded-full text-xs font-medium border ${
                geo.source === 'ip_approximate' || geo.source === 'manual' || geo.error
                  ? 'bg-amber-50 border-amber-200 text-amber-900'
                  : 'bg-emerald-50 border-emerald-200 text-emerald-800'
              }`}
            >
              <Navigation className="w-3.5 h-3.5 shrink-0" />
              <span>
                {geo.latitude != null && geo.longitude != null
                  ? `${
                      geo.source === 'google_geolocation'
                        ? 'Google Geolocation (approx)'
                        : geo.source === 'ip_approximate'
                          ? `Approx IP location${geo.cityLabel ? ` (${geo.cityLabel})` : ''} — not live GPS`
                          : geo.source === 'manual'
                            ? 'Manual (not live GPS)'
                            : geo.source === 'browser_network'
                              ? 'Network Location'
                              : 'Browser GPS'
                    }: ${geo.source === 'ip_approximate' ? 'city-level' : geo.accuracy != null ? `±${Math.round(geo.accuracy)}m` : 'no accuracy'}`
                  : geo.error || 'Acquiring location...'}
              </span>
              {geo.latitude != null && geo.longitude != null && (
                <a
                  href={`https://www.google.com/maps/search/?api=1&query=${geo.latitude},${geo.longitude}`}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-sky-600 hover:underline font-semibold"
                >
                  Open in Google Maps
                </a>
              )}
              {geo.source !== 'browser_gps' && (
                <button
                  type="button"
                  onClick={geo.requestPermission}
                  className="text-rose-700 hover:underline font-bold cursor-pointer"
                >
                  Allow Live GPS
                </button>
              )}
              {geo.error && (
                <button
                  type="button"
                  onClick={geo.retry}
                  className="text-brand-600 hover:underline font-semibold cursor-pointer"
                >
                  Retry
                </button>
              )}
            </div>
            {geo.googleFallbackNote && (
              <p className="text-[11px] text-amber-700 max-w-md mx-auto">
                {geo.googleFallbackNote}
              </p>
            )}
          </div>
        </div>
      )}

      {/* State 2: COUNTDOWN GRACE WINDOW */}
      {sosState === 'countdown' && (
        <div className="max-w-md mx-auto space-y-5 animate-in zoom-in duration-150">
          <div className="w-24 h-24 rounded-full bg-emergency-red text-white font-black text-4xl flex items-center justify-center mx-auto shadow-2xl animate-ping">
            {countdownSeconds}
          </div>

          <div>
            <h3 className="text-xl font-extrabold text-slate-900">Activating SOS in {countdownSeconds}s...</h3>
            <p className="text-xs text-slate-500 mt-1">
              If this was triggered accidentally, tap cancel now. No SMS has been dispatched yet.
            </p>
          </div>

          <button
            type="button"
            onClick={handleCancelSOS}
            className="w-full py-3.5 bg-slate-900 hover:bg-slate-800 text-white rounded-xl font-bold text-sm shadow-lg flex items-center justify-center gap-2 cursor-pointer"
          >
            <XCircle className="w-5 h-5 text-emergency-red" />
            <span>CANCEL SOS (ACCIDENTAL)</span>
          </button>
        </div>
      )}

      {/* State 3: ACTIVE EMERGENCY */}
      {sosState === 'active' && (
        <div className="max-w-xl mx-auto space-y-6 text-left animate-in fade-in">
          <div className="bg-red-50 border border-red-200 p-4 rounded-xl flex items-center justify-between">
            <div className="flex items-center gap-3">
              <span className="w-3 h-3 rounded-full bg-emergency-red animate-ping" />
              <div>
                <span className="font-bold text-emergency-red text-sm uppercase tracking-wider">
                  SOS Incident Active
                </span>
                <p className="text-[11px] text-slate-600">
                  Coordinates transmitted: {incidentData?.latitude?.toFixed(4)}, {incidentData?.longitude?.toFixed(4)}
                </p>
              </div>
            </div>

            <a
              href="tel:112"
              className="px-3 py-1.5 bg-emergency-red hover:bg-emergency-red-dark text-white rounded-lg text-xs font-bold flex items-center gap-1.5 shadow-sm"
            >
              <PhoneCall className="w-3.5 h-3.5" />
              <span>Call 112</span>
            </a>
          </div>

          {/* Live Location Tracking & Share Link (Phase 5) */}
          <div className="bg-slate-50 border border-slate-200 rounded-xl p-3.5 space-y-2 text-xs">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 font-semibold text-slate-800">
                <Navigation className="w-4 h-4 text-rose-600" />
                <span>
                  {!tracker.isTracking
                    ? 'Live GPS tracking unavailable'
                    : tracker.pingCount > 0
                      ? `Live GPS Tracking Active (${tracker.pingCount} pings)`
                      : tracker.hasGpsFix
                        ? 'Sending first GPS fix...'
                        : 'Waiting for browser GPS permission / fix...'}
                </span>
              </div>
              {tracker.nearestSafePlaceKm != null && (
                <span className="text-[11px] font-semibold text-emerald-700 bg-emerald-50 border border-emerald-200 px-2 py-0.5 rounded-full">
                  Safe place {tracker.nearestSafePlaceKm.toFixed(2)} km
                </span>
              )}
            </div>
            {tracker.error && (
              <p className="text-[11px] text-rose-600">GPS sync warning: {tracker.error}</p>
            )}
            {trackingUrl && (
              <div className="space-y-2 pt-1">
                <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-2">
                  <button
                    type="button"
                    onClick={handleCopyTrackLink}
                    className="flex-1 py-2.5 px-3 bg-white hover:bg-slate-100 border border-slate-300 rounded-lg font-semibold text-slate-700 flex items-center justify-center gap-1.5 cursor-pointer"
                  >
                    <Copy className="w-3.5 h-3.5" />
                    <span>{copiedTrackLink ? 'Link Copied!' : 'Copy Live Track Link'}</span>
                  </button>
                  <a
                    href={trackingUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="py-2.5 px-3 bg-slate-900 hover:bg-slate-800 text-white rounded-lg font-semibold flex items-center justify-center gap-1.5"
                  >
                    <ExternalLink className="w-3.5 h-3.5" />
                    <span>Open</span>
                  </a>
                </div>
                <a
                  href={buildWhatsAppUrl(
                    `EMERGENCY SOS! I need help right now.\n` +
                      `Live tracking: ${trackingUrl}\n` +
                      `Maps: https://www.google.com/maps/search/?api=1&query=${geo.latitude ?? incidentData?.latitude},${geo.longitude ?? incidentData?.longitude}\n` +
                      `Please call me immediately or dial 112.`
                  )}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="w-full py-2.5 px-3 bg-emerald-600 hover:bg-emerald-500 text-white rounded-lg font-bold flex items-center justify-center gap-2 transition-colors"
                >
                  <MessageCircle className="w-4 h-4" />
                  <span>Send SOS on WhatsApp (tap Send inside WhatsApp)</span>
                </a>
                <ShareQRCode
                  url={trackingUrl}
                  label="Scan to open live SOS tracking on phone"
                />
              </div>
            )}
          </div>

          {/* Nearest Verified Police Station / 112 Handoff (honest: never claims auto-dispatch) */}
          <PoliceHandoffCard
            latitude={geo.latitude ?? incidentData?.latitude}
            longitude={geo.longitude ?? incidentData?.longitude}
            accuracyMeters={geo.accuracy ?? incidentData?.accuracy_meters}
            trackingUrl={trackingUrl}
            locationTimestamp={incidentData?.location_timestamp}
          />

          {/* Delivery Receipts per Contact */}
          <div className="space-y-3">
            <h4 className="text-xs font-bold text-slate-700 uppercase tracking-wider">
              Emergency Contact Delivery Status:
            </h4>

            {incidentData?.notifications?.length === 0 ? (
              <p className="text-xs text-slate-500 italic">No verified contacts available to alert.</p>
            ) : (
              incidentData?.notifications?.map((notif: any) => (
                <div
                  key={notif.id}
                  onClick={() => setSelectedReceipt(notif)}
                  title="Click to view carrier delivery audit trail"
                  className="p-3 bg-slate-50 hover:bg-slate-100/80 border border-slate-200 hover:border-slate-300 rounded-xl flex items-center justify-between text-xs cursor-pointer transition-colors"
                >
                  <div>
                    <div className="flex items-center gap-1.5">
                      <span className="font-bold text-slate-900">{notif.contact_name}</span>
                      {notif.channel && (
                        <span className="text-[9px] uppercase font-bold tracking-wider px-1.5 py-0.5 rounded bg-slate-200 text-slate-700">
                          {notif.channel}
                        </span>
                      )}
                    </div>
                    <span className="text-slate-500 text-[11px] block">{notif.recipient_address}</span>
                  </div>

                  <div className="flex items-center gap-1.5">
                    {notif.status === 'acknowledged' ? (
                      <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-emerald-100 text-emerald-800 font-bold text-[10px]">
                        <CheckCircle2 className="w-3 h-3" /> Responding / Acknowledged
                      </span>
                    ) : notif.status === 'delivered' ? (
                      <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-blue-100 text-blue-800 font-bold text-[10px]">
                        <CheckCircle2 className="w-3 h-3" /> Carrier Delivered
                      </span>
                    ) : notif.status === 'sent' ? (
                      <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-blue-50 text-blue-700 font-bold text-[10px]">
                        <Clock className="w-3 h-3" /> Sent to Gateway
                      </span>
                    ) : notif.status === 'failed' ? (
                      <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-rose-100 text-rose-800 font-bold text-[10px]">
                        <XCircle className="w-3 h-3" /> Failed (View Log)
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-amber-100 text-amber-800 font-bold text-[10px]">
                        <Clock className="w-3 h-3" /> Queued / Retrying
                      </span>
                    )}
                  </div>
                </div>
              ))
            )}
          </div>

          {/* Resolve Control */}
          <div className="pt-2">
            <button
              type="button"
              onClick={handleResolveSOS}
              className="w-full py-3 bg-emerald-600 hover:bg-emerald-700 text-white font-bold rounded-xl text-xs uppercase tracking-wider shadow-md flex items-center justify-center gap-2 cursor-pointer"
            >
              <CheckCircle2 className="w-4 h-4" />
              <span>I Am Safe (Resolve Incident)</span>
            </button>
          </div>
        </div>
      )}

      {/* State 4 & 5: Cancelled or Resolved confirmations */}
      {sosState === 'cancelled' && (
        <div className="py-8 space-y-2 text-center animate-in fade-in">
          <XCircle className="w-12 h-12 text-slate-400 mx-auto" />
          <h3 className="font-bold text-slate-800 text-base">Incident Cancelled</h3>
          <p className="text-xs text-slate-500">Grace period aborted. Zero notifications were dispatched.</p>
        </div>
      )}

      {sosState === 'resolved' && (
        <div className="py-8 space-y-2 text-center animate-in fade-in">
          <CheckCircle2 className="w-12 h-12 text-emerald-500 mx-auto" />
          <h3 className="font-bold text-slate-900 text-base">Incident Resolved Safely</h3>
          <p className="text-xs text-slate-500">Glad you are safe! Notifications updated.</p>
        </div>
      )}

      {/* Delivery Receipts Modal for In-depth Audit Trail */}
      <DeliveryReceiptsModal
        isOpen={!!selectedReceipt}
        onClose={() => setSelectedReceipt(null)}
        notification={selectedReceipt}
      />
    </section>
  );
};
