/**
 * useLocationTracker — Phase 5
 * Watches the device GPS and pushes pings to the backend every `intervalMs`
 * during an active SOS incident. Stops automatically when incidentId is null.
 */
import { useCallback, useEffect, useRef, useState } from 'react';
import { API_BASE_URL as API_BASE } from '../config/api';

const DEFAULT_INTERVAL_MS = 5000; // push every 5 seconds

export interface TrackerState {
  isTracking: boolean;
  pingCount: number;
  lastPushedAt: Date | null;
  error: string | null;
  nearestSafePlaceKm: number | null;
}

export function useLocationTracker(
  incidentId: string | null,
  accessToken: string | null,
  intervalMs = DEFAULT_INTERVAL_MS
): TrackerState {
  const [state, setState] = useState<TrackerState>({
    isTracking: false,
    pingCount: 0,
    lastPushedAt: null,
    error: null,
    nearestSafePlaceKm: null,
  });

  const sequenceRef = useRef(0);
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const watchIdRef = useRef<number | null>(null);
  const latestPosRef = useRef<GeolocationPosition | null>(null);

  const pushPing = useCallback(async () => {
    if (!incidentId || !accessToken || !latestPosRef.current) return;

    const pos = latestPosRef.current;
    const seq = sequenceRef.current++;

    try {
      const res = await fetch(`${API_BASE}/incidents/${incidentId}/location`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${accessToken}`,
        },
        body: JSON.stringify({
          latitude: pos.coords.latitude,
          longitude: pos.coords.longitude,
          accuracy_metres: pos.coords.accuracy,
          speed_ms: pos.coords.speed ?? undefined,
          heading_deg: pos.coords.heading ?? undefined,
          sequence: seq,
        }),
      });

      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();

      setState((prev) => ({
        ...prev,
        pingCount: prev.pingCount + 1,
        lastPushedAt: new Date(),
        error: null,
        nearestSafePlaceKm: data.nearest_safe_place_distance_km ?? null,
      }));
    } catch (err) {
      setState((prev) => ({
        ...prev,
        error: err instanceof Error ? err.message : 'Push failed',
      }));
    }
  }, [incidentId, accessToken]);

  useEffect(() => {
    if (!incidentId || !accessToken) {
      // Clean up if incident ends
      if (watchIdRef.current !== null) {
        navigator.geolocation?.clearWatch(watchIdRef.current);
        watchIdRef.current = null;
      }
      if (intervalRef.current) {
        clearInterval(intervalRef.current);
        intervalRef.current = null;
      }
      setState((prev) => ({ ...prev, isTracking: false }));
      return;
    }

    if (!navigator.geolocation) {
      setState((prev) => ({ ...prev, error: 'Geolocation not supported on this device' }));
      return;
    }

    // Start GPS watch
    watchIdRef.current = navigator.geolocation.watchPosition(
      (pos) => { latestPosRef.current = pos; },
      (err) => setState((prev) => ({ ...prev, error: err.message })),
      { enableHighAccuracy: true, maximumAge: 5000, timeout: 10000 }
    );

    setState((prev) => ({ ...prev, isTracking: true, error: null }));

    // Push immediately then on interval
    pushPing();
    intervalRef.current = setInterval(pushPing, intervalMs);

    return () => {
      if (watchIdRef.current !== null) {
        navigator.geolocation.clearWatch(watchIdRef.current);
        watchIdRef.current = null;
      }
      if (intervalRef.current) {
        clearInterval(intervalRef.current);
        intervalRef.current = null;
      }
    };
  }, [incidentId, accessToken, intervalMs, pushPing]);

  return state;
}
