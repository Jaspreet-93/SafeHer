import { useState, useEffect } from 'react';

export interface GeoLocationState {
  latitude: number | null;
  longitude: number | null;
  accuracy: number | null;
  timestamp: number | null;
  error: string | null;
  loading: boolean;
  permissionDenied: boolean;
}

export const useGeolocation = (enabled: boolean = true) => {
  const [location, setLocation] = useState<GeoLocationState>({
    latitude: null,
    longitude: null,
    accuracy: null,
    timestamp: null,
    error: null,
    loading: enabled,
    permissionDenied: false,
  });

  useEffect(() => {
    if (!enabled) return;

    if (!navigator.geolocation) {
      setLocation((prev) => ({
        ...prev,
        error: 'Geolocation is not supported by your browser.',
        loading: false,
        permissionDenied: false,
      }));
      return;
    }

    let cancelled = false;
    let watchId: number | null = null;
    let usedFallback = false;

    const handleSuccess = (position: GeolocationPosition) => {
      if (cancelled) return;
      setLocation({
        latitude: position.coords.latitude,
        longitude: position.coords.longitude,
        accuracy: position.coords.accuracy,
        timestamp: position.timestamp,
        error: null,
        loading: false,
        permissionDenied: false,
      });
    };

    const startWatch = (highAccuracy: boolean) => {
      if (watchId !== null) {
        navigator.geolocation.clearWatch(watchId);
      }
      const options: PositionOptions = {
        enableHighAccuracy: highAccuracy,
        timeout: highAccuracy ? 8000 : 15000,
        maximumAge: highAccuracy ? 10000 : 60000,
      };
      const onErr = (error: GeolocationPositionError) => {
        if (cancelled) return;
        // Desktop browsers without GPS hardware often fail high-accuracy mode with TIMEOUT / UNAVAILABLE.
        // Fall back once to network/Wi-Fi accuracy before reporting failure.
        if (
          highAccuracy &&
          !usedFallback &&
          (error.code === error.TIMEOUT || error.code === error.POSITION_UNAVAILABLE)
        ) {
          usedFallback = true;
          startWatch(false);
          return;
        }
        let errorMsg = 'Failed to retrieve location.';
        let denied = false;
        switch (error.code) {
          case error.PERMISSION_DENIED:
            denied = true;
            errorMsg =
              'Location permission was denied. Allow location access in browser site settings.';
            break;
          case error.POSITION_UNAVAILABLE:
            errorMsg =
              'Location unavailable. Enable Location Services in your OS/browser settings.';
            break;
          case error.TIMEOUT:
            errorMsg = 'Location request timed out. Check GPS or network location settings.';
            break;
        }
        setLocation((prev) => ({
          ...prev,
          error: errorMsg,
          loading: false,
          permissionDenied: denied,
        }));
      };

      navigator.geolocation.getCurrentPosition(handleSuccess, onErr, options);
      watchId = navigator.geolocation.watchPosition(handleSuccess, onErr, options);
    };

    startWatch(true);

    return () => {
      cancelled = true;
      if (watchId !== null) {
        navigator.geolocation.clearWatch(watchId);
      }
    };
  }, [enabled]);

  return location;
};
