/**
 * useLocationTracker — Phase 5 (Hardened)
 * Watches the device GPS and pushes breadcrumb pings to the backend every `intervalMs`
 * during an active SOS incident. Accepts an optional initial position from useGeolocation
 * so an already-acquired fix is transmitted immediately instead of waiting for a new watch event.
 */
import { useCallback, useEffect, useRef, useState } from 'react';
import { API_BASE_URL as API_BASE } from '../config/api';

const DEFAULT_INTERVAL_MS = 5000;

export interface TrackerInitialPosition {
  latitude: number | null;
  longitude: number | null;
  accuracy: number | null;
  timestamp: number | null;
}

export interface TrackerState {
  isTracking: boolean;
  hasGpsFix: boolean;
  pingCount: number;
  lastPushedAt: Date | null;
  error: string | null;
  nearestSafePlaceKm: number | null;
}

interface SimplePosition {
  latitude: number;
  longitude: number;
  accuracy: number | null;
  speed: number | null;
  heading: number | null;
}

export function useLocationTracker(
  incidentId: string | null,
  accessToken: string | null,
  initialPosition?: TrackerInitialPosition | null,
  intervalMs = DEFAULT_INTERVAL_MS
): TrackerState {
  const [state, setState] = useState<TrackerState>({
    isTracking: false,
    hasGpsFix: false,
    pingCount: 0,
    lastPushedAt: null,
    error: null,
    nearestSafePlaceKm: null,
  });

  const sequenceRef = useRef(0);
  const inFlightRef = useRef(false);
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const watchIdRef = useRef<number | null>(null);
  const latestPosRef = useRef<SimplePosition | null>(null);

  // Sync any existing fix from useGeolocation right away
  useEffect(() => {
    if (
      initialPosition &&
      initialPosition.latitude != null &&
      initialPosition.longitude != null
    ) {
      latestPosRef.current = {
        latitude: initialPosition.latitude,
        longitude: initialPosition.longitude,
        accuracy: initialPosition.accuracy,
        speed: null,
        heading: null,
      };
      setState((prev) => (prev.hasGpsFix ? prev : { ...prev, hasGpsFix: true }));
    }
  }, [
    initialPosition?.latitude,
    initialPosition?.longitude,
    initialPosition?.accuracy,
  ]);

  const pushPing = useCallback(async () => {
    if (!incidentId || !accessToken || !latestPosRef.current || inFlightRef.current) return;

    const pos = latestPosRef.current;
    const seq = sequenceRef.current;
    inFlightRef.current = true;

    try {
      const res = await fetch(`${API_BASE}/incidents/${incidentId}/location`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${accessToken}`,
        },
        body: JSON.stringify({
          latitude: pos.latitude,
          longitude: pos.longitude,
          accuracy_metres: pos.accuracy ?? undefined,
          speed_ms: pos.speed ?? undefined,
          heading_deg: pos.heading ?? undefined,
          sequence: seq,
        }),
      });

      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      sequenceRef.current = seq + 1;

      setState((prev) => ({
        ...prev,
        hasGpsFix: true,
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
    } finally {
      inFlightRef.current = false;
    }
  }, [incidentId, accessToken]);

  useEffect(() => {
    if (!incidentId || !accessToken) {
      if (watchIdRef.current !== null) {
        navigator.geolocation?.clearWatch(watchIdRef.current);
        watchIdRef.current = null;
      }
      if (intervalRef.current) {
        clearInterval(intervalRef.current);
        intervalRef.current = null;
      }
      sequenceRef.current = 0;
      setState((prev) => ({ ...prev, isTracking: false, pingCount: 0 }));
      return;
    }

    if (!navigator.geolocation) {
      setState((prev) => ({
        ...prev,
        isTracking: false,
        error: 'Geolocation not supported on this device',
      }));
      return;
    }

    let cancelled = false;
    let usedFallback = false;

    const handlePos = (pos: GeolocationPosition) => {
      if (cancelled) return;
      latestPosRef.current = {
        latitude: pos.coords.latitude,
        longitude: pos.coords.longitude,
        accuracy: pos.coords.accuracy,
        speed: pos.coords.speed,
        heading: pos.coords.heading,
      };
      setState((prev) => ({ ...prev, hasGpsFix: true, error: null }));
      // Push immediately when first fix arrives instead of waiting for next interval tick
      if (sequenceRef.current === 0) {
        void pushPing();
      }
    };

    const startWatch = (highAccuracy: boolean) => {
      if (watchIdRef.current !== null) {
        navigator.geolocation.clearWatch(watchIdRef.current);
      }
      const opts: PositionOptions = {
        enableHighAccuracy: highAccuracy,
        maximumAge: highAccuracy ? 5000 : 60000,
        timeout: highAccuracy ? 8000 : 15000,
      };
      watchIdRef.current = navigator.geolocation.watchPosition(
        handlePos,
        (err) => {
          if (cancelled) return;
          if (
            highAccuracy &&
            !usedFallback &&
            (err.code === err.TIMEOUT || err.code === err.POSITION_UNAVAILABLE)
          ) {
            usedFallback = true;
            startWatch(false);
            return;
          }
          setState((prev) => ({
            ...prev,
            error:
              err.code === err.PERMISSION_DENIED
                ? 'Location permission denied — enable GPS in browser settings.'
                : err.message,
          }));
        },
        opts
      );
    };

    setState((prev) => ({ ...prev, isTracking: true, error: null }));
    startWatch(true);

    // Push immediately if initialPosition is already available
    if (latestPosRef.current) {
      void pushPing();
    }
    intervalRef.current = setInterval(() => void pushPing(), intervalMs);

    return () => {
      cancelled = true;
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
