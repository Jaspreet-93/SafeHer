import { useCallback, useEffect, useRef, useState } from 'react';
import { API_BASE_URL } from '../config/api';

export type LocationSource =
  | 'browser_gps'
  | 'browser_network'
  | 'google_geolocation'
  | 'ip_approximate'
  | 'manual'
  | null;

export type LocationPermissionState = 'granted' | 'prompt' | 'denied' | 'unsupported' | 'unknown';

export interface GeoLocationState {
  latitude: number | null;
  longitude: number | null;
  accuracy: number | null;
  timestamp: number | null;
  error: string | null;
  loading: boolean;
  permissionDenied: boolean;
  permissionState: LocationPermissionState;
  source: LocationSource;
  googleFallbackNote: string | null;
  cityLabel: string | null;
}

export const useGeolocation = (enabled: boolean = true) => {
  const [attempt, setAttempt] = useState(0);
  // Tracks whether a real browser GPS/network fix was acquired so transient watch
  // timeouts or fallbacks NEVER overwrite accurate coordinates with approximate IP data.
  const hasBrowserFixRef = useRef(false);
  const manualOverrideRef = useRef(false);

  const [location, setLocation] = useState<GeoLocationState>({
    latitude: null,
    longitude: null,
    accuracy: null,
    timestamp: null,
    error: null,
    loading: enabled,
    permissionDenied: false,
    permissionState: 'unknown',
    source: null,
    googleFallbackNote: null,
    cityLabel: null,
  });

  // Track live browser geolocation permission changes (granted / prompt / denied)
  useEffect(() => {
    if (!navigator.geolocation) {
      setLocation((prev) => ({ ...prev, permissionState: 'unsupported' }));
      return;
    }
    if (!navigator.permissions?.query) return;

    let active = true;
    let statusRef: PermissionStatus | null = null;
    const syncState = () => {
      if (!active || !statusRef) return;
      const state = statusRef.state as LocationPermissionState;
      setLocation((prev) => ({
        ...prev,
        permissionState: state,
        permissionDenied: state === 'denied',
      }));
    };

    navigator.permissions
      .query({ name: 'geolocation' as PermissionName })
      .then((status) => {
        if (!active) return;
        statusRef = status;
        syncState();
        status.addEventListener('change', syncState);
      })
      .catch(() => {
        // Older browsers may reject permissions.query for geolocation
      });

    return () => {
      active = false;
      statusRef?.removeEventListener('change', syncState);
    };
  }, []);

  const retry = useCallback(() => {
    manualOverrideRef.current = false;
    hasBrowserFixRef.current = false;
    setLocation((prev) => ({
      ...prev,
      loading: true,
      error: null,
      googleFallbackNote: null,
    }));
    setAttempt((n) => n + 1);
  }, []);

  // Explicitly triggers the browser permission prompt for fresh high-accuracy GPS
  const requestPermission = useCallback(() => {
    if (!navigator.geolocation) {
      retry();
      return;
    }
    manualOverrideRef.current = false;
    setLocation((prev) => ({ ...prev, loading: true, error: null, googleFallbackNote: null }));
    navigator.geolocation.getCurrentPosition(
      (position) => {
        hasBrowserFixRef.current = true;
        setLocation({
          latitude: position.coords.latitude,
          longitude: position.coords.longitude,
          accuracy: position.coords.accuracy,
          timestamp: position.timestamp,
          error: null,
          loading: false,
          permissionDenied: false,
          permissionState: 'granted',
          source: 'browser_gps',
          googleFallbackNote: null,
          cityLabel: null,
        });
        // Restart watch in background to keep streaming fresh GPS coordinates
        // (hasBrowserFixRef stays true so a transient timeout won't clobber this fix)
        setAttempt((n) => n + 1);
      },
      (err) => {
        const denied = err.code === err.PERMISSION_DENIED;
        setLocation((prev) => ({
          ...prev,
          loading: false,
          permissionDenied: denied,
          permissionState: denied ? 'denied' : prev.permissionState,
          error: denied
            ? 'Location permission blocked. Click the lock icon next to the address bar → Allow Location, then tap Retry.'
            : 'High-accuracy GPS unavailable on this device. Move outdoors or enable Windows/Phone Location Services.',
        }));
      },
      { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 }
    );
  }, [retry]);

  const setManualLocation = useCallback((lat: number, lng: number) => {
    manualOverrideRef.current = true;
    setLocation((prev) => ({
      ...prev,
      latitude: lat,
      longitude: lng,
      accuracy: null,
      timestamp: Date.now(),
      error: null,
      loading: false,
      permissionDenied: false,
      source: 'manual',
      googleFallbackNote: 'Manual location entered (NOT live GPS).',
      cityLabel: null,
    }));
  }, []);

  useEffect(() => {
    if (!enabled) return;

    let cancelled = false;
    let watchId: number | null = null;
    let usedNetworkFallback = false;
    let triedGoogleFallback = false;

    const tryIpFallback = async (browserErrMsg: string, denied: boolean) => {
      if (hasBrowserFixRef.current || manualOverrideRef.current || cancelled) return false;
      try {
        const res = await fetch(`${API_BASE_URL}/location/geolocate-ip`, {
          method: 'POST',
        });
        if (cancelled || hasBrowserFixRef.current || manualOverrideRef.current) return false;
        if (res.ok) {
          const data = await res.json();
          const label = [data.city, data.region].filter(Boolean).join(', ') || null;
          setLocation((prev) => ({
            ...prev,
            latitude: data.latitude,
            longitude: data.longitude,
            accuracy: data.accuracy_m ?? 10000,
            timestamp: Date.now(),
            error: null,
            loading: false,
            permissionDenied: denied,
            permissionState: denied ? 'denied' : prev.permissionState,
            source: 'ip_approximate',
            cityLabel: label,
            googleFallbackNote: `Approximate IP location${label ? ` (${label})` : ''} — NOT live GPS. Allow browser location for street-level accuracy.`,
          }));
          return true;
        }
      } catch {
        // Fall through to honest error state
      }
      if (!cancelled && !hasBrowserFixRef.current && !manualOverrideRef.current) {
        setLocation((prev) => ({
          ...prev,
          error: browserErrMsg,
          loading: false,
          permissionDenied: denied,
          googleFallbackNote:
            'Could not reach IP geolocation fallback. Enable browser location or set coordinates manually.',
        }));
      }
      return false;
    };

    const tryGoogleFallback = async (browserErrMsg: string, denied: boolean) => {
      if (triedGoogleFallback || cancelled || hasBrowserFixRef.current || manualOverrideRef.current) {
        return;
      }
      triedGoogleFallback = true;

      const accessToken = localStorage.getItem('safeher_access_token');
      const googleDisabled = sessionStorage.getItem('safeher_google_geo_503') === '1';
      if (accessToken && !googleDisabled) {
        try {
          const res = await fetch(`${API_BASE_URL}/location/geolocate-google`, {
            method: 'POST',
            headers: { Authorization: `Bearer ${accessToken}` },
          });
          if (cancelled || hasBrowserFixRef.current || manualOverrideRef.current) return;
          if (res.status === 503) {
            sessionStorage.setItem('safeher_google_geo_503', '1');
          } else if (res.ok) {
            const data = await res.json();
            setLocation((prev) => ({
              ...prev,
              latitude: data.latitude,
              longitude: data.longitude,
              accuracy: data.accuracy_m ?? null,
              timestamp: Date.now(),
              error: null,
              loading: false,
              permissionDenied: denied,
              permissionState: denied ? 'denied' : prev.permissionState,
              source: 'google_geolocation',
              cityLabel: null,
              googleFallbackNote:
                'Using Google Geolocation API (approximate IP/network fix, not hardware GPS).',
            }));
            return;
          }
        } catch {
          // Proceed to free IP geolocation fallback
        }
      }

      await tryIpFallback(browserErrMsg, denied);
    };

    if (!navigator.geolocation) {
      void tryGoogleFallback('Geolocation is not supported by your browser.', false);
      return;
    }

    const startWatch = (highAccuracy: boolean) => {
      if (watchId !== null) {
        navigator.geolocation.clearWatch(watchId);
      }
      const options: PositionOptions = {
        enableHighAccuracy: highAccuracy,
        timeout: highAccuracy ? 15000 : 12000,
        maximumAge: highAccuracy ? 0 : 30000,
      };
      const handleSuccess = (position: GeolocationPosition) => {
        if (cancelled || manualOverrideRef.current) return;
        hasBrowserFixRef.current = true;
        setLocation({
          latitude: position.coords.latitude,
          longitude: position.coords.longitude,
          accuracy: position.coords.accuracy,
          timestamp: position.timestamp,
          error: null,
          loading: false,
          permissionDenied: false,
          permissionState: 'granted',
          source: highAccuracy ? 'browser_gps' : 'browser_network',
          googleFallbackNote: null,
          cityLabel: null,
        });
      };
      const onErr = (error: GeolocationPositionError) => {
        if (cancelled || manualOverrideRef.current) return;
        if (
          highAccuracy &&
          !usedNetworkFallback &&
          (error.code === error.TIMEOUT || error.code === error.POSITION_UNAVAILABLE)
        ) {
          usedNetworkFallback = true;
          startWatch(false);
          return;
        }
        // Never overwrite an already-acquired real browser GPS fix with approximate IP data
        if (hasBrowserFixRef.current && error.code !== error.PERMISSION_DENIED) {
          return;
        }
        let errorMsg = 'Failed to retrieve location.';
        let denied = false;
        switch (error.code) {
          case error.PERMISSION_DENIED:
            denied = true;
            hasBrowserFixRef.current = false;
            errorMsg =
              'Location permission denied. Allow location access in browser site settings.';
            break;
          case error.POSITION_UNAVAILABLE:
            errorMsg =
              'Location unavailable. Enable Location Services in Windows Settings → Privacy & security → Location.';
            break;
          case error.TIMEOUT:
            errorMsg =
              'Browser location timed out. Check Windows Location Services or try Allow Live GPS again.';
            break;
        }
        void tryGoogleFallback(errorMsg, denied);
      };

      // Single continuous watchPosition avoids parallel getCurrentPosition/watchPosition error races
      watchId = navigator.geolocation.watchPosition(handleSuccess, onErr, options);
    };

    startWatch(true);

    return () => {
      cancelled = true;
      if (watchId !== null) {
        navigator.geolocation.clearWatch(watchId);
      }
    };
  }, [enabled, attempt]);

  return { ...location, retry, requestPermission, setManualLocation };
};
