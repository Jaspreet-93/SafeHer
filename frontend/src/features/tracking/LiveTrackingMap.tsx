/**
 * LiveTrackingMap — Phase 5
 * Leaflet map showing the victim's breadcrumb trail and nearest safe place.
 * Used both by the victim (self-view) and by contacts via share_token.
 */
import React, { useEffect, useRef } from 'react';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import { escapeHtml, parseUtcDate } from '../../config/api';

export interface TrailPoint {
  id: string;
  latitude: number;
  longitude: number;
  sequence: number;
  recorded_at: string;
  accuracy_metres?: number | null;
  nearest_safe_place_distance_km?: number | null;
}

interface LiveTrackingMapProps {
  trail: TrailPoint[];
  safetyScore?: number | null;
  nearestSafePlaceName?: string | null;
  nearestSafePlaceId?: string | null;
}

function createVictimIcon(isLatest: boolean): L.DivIcon {
  const size = isLatest ? 20 : 10;
  const bg = isLatest ? '#ef4444' : '#fca5a5';
  const ring = isLatest ? 'box-shadow:0 0 0 5px rgba(239,68,68,0.3);' : '';
  return L.divIcon({
    className: '',
    html: `<div style="
      width:${size}px;height:${size}px;border-radius:50%;
      background:${bg};border:2.5px solid #fff;${ring}
      transition:all .3s;
    "></div>`,
    iconSize: [size, size],
    iconAnchor: [size / 2, size / 2],
  });
}

export const LiveTrackingMap: React.FC<LiveTrackingMapProps> = ({
  trail,
  safetyScore,
  nearestSafePlaceName,
}) => {
  const mapRef = useRef<HTMLDivElement>(null);
  const leafletMap = useRef<L.Map | null>(null);
  const markersRef = useRef<L.Marker[]>([]);
  const polylineRef = useRef<L.Polyline | null>(null);

  // Initialise map
  useEffect(() => {
    if (!mapRef.current || leafletMap.current) return;

    const initialLat = trail[trail.length - 1]?.latitude ?? 28.6139;
    const initialLng = trail[trail.length - 1]?.longitude ?? 77.2090;

    const map = L.map(mapRef.current, {
      center: [initialLat, initialLng],
      zoom: 15,
      zoomControl: true,
    });

    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '© OpenStreetMap contributors',
      maxZoom: 19,
    }).addTo(map);

    leafletMap.current = map;

    const resizeTimer = window.setTimeout(() => {
      map.invalidateSize();
    }, 100);

    return () => {
      window.clearTimeout(resizeTimer);
      map.remove();
      leafletMap.current = null;
    };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // Update trail on map
  useEffect(() => {
    const map = leafletMap.current;
    if (!map || trail.length === 0) return;

    // Remove old markers
    markersRef.current.forEach((m) => m.remove());
    markersRef.current = [];

    // Remove old polyline
    polylineRef.current?.remove();

    // Draw breadcrumb polyline
    const latLngs = trail.map((p) => [p.latitude, p.longitude] as [number, number]);
    polylineRef.current = L.polyline(latLngs, {
      color: '#ef4444',
      weight: 3,
      opacity: 0.7,
      dashArray: '6,4',
    }).addTo(map);

    // Add markers — small dots for history, large dot for latest
    trail.forEach((point, idx) => {
      const isLatest = idx === trail.length - 1;
      const marker = L.marker([point.latitude, point.longitude], {
        icon: createVictimIcon(isLatest),
        zIndexOffset: isLatest ? 1000 : 0,
      }).addTo(map);

      if (isLatest) {
        const recordedDate = parseUtcDate(point.recorded_at);
        const ageSec = Math.max(
          0,
          Math.floor((Date.now() - recordedDate.getTime()) / 1000)
        );
        const isStale = ageSec > 120;
        const timeStr = escapeHtml(recordedDate.toLocaleTimeString());
        const accStr =
          point.accuracy_metres != null
            ? `±${Math.round(point.accuracy_metres)}m accuracy`
            : 'Accuracy unavailable';
        const distStr = point.nearest_safe_place_distance_km != null
          ? escapeHtml(`${point.nearest_safe_place_distance_km.toFixed(2)} km from safe place`)
          : '';
        marker.bindPopup(`
          <div style="font-family:Inter,sans-serif;font-size:12px;line-height:1.4">
            <strong>${isStale ? '⚠️ Last known location (stale)' : '📍 Last known location'}</strong><br>
            <span style="color:#6b7280">Recorded: ${timeStr} (${ageSec}s ago)</span><br>
            <span style="color:#4b5563">${escapeHtml(accStr)}</span><br>
            ${distStr ? `<span style="color:#059669">${distStr}</span>` : ''}
          </div>
        `).openPopup();
      }

      markersRef.current.push(marker);
    });

    // Pan to latest point
    const latest = trail[trail.length - 1];
    map.panTo([latest.latitude, latest.longitude], { animate: true });
  }, [trail]);

  // Safety score overlay colour
  const scoreColor =
    safetyScore == null ? '#6b7280'
    : safetyScore >= 70 ? '#059669'
    : safetyScore >= 40 ? '#d97706'
    : '#dc2626';

  return (
    <div style={{ position: 'relative', width: '100%', height: '100%', minHeight: '460px' }}>
      <div
        ref={mapRef}
        style={{ width: '100%', height: '100%', minHeight: '460px', borderRadius: '16px' }}
      />

      {/* Safety Score HUD */}
      {safetyScore != null && (
        <div style={{
          position: 'absolute', top: 12, right: 12, zIndex: 1000,
          background: 'rgba(15,23,42,0.88)', backdropFilter: 'blur(8px)',
          borderRadius: '12px', padding: '10px 14px', color: '#fff',
          fontSize: '12px', fontFamily: 'Inter,sans-serif', minWidth: '130px',
          border: `1.5px solid ${scoreColor}40`,
        }}>
          <div style={{ color: '#94a3b8', fontSize: '10px', fontWeight: 600, marginBottom: 4 }}>
            ROUTE SAFETY
          </div>
          <div style={{ fontSize: '28px', fontWeight: 900, color: scoreColor, lineHeight: 1 }}>
            {Math.round(safetyScore)}
            <span style={{ fontSize: '14px', color: '#94a3b8' }}>/100</span>
          </div>
          {nearestSafePlaceName && (
            <div style={{ color: '#64748b', fontSize: '10px', marginTop: 4 }}>
              Nearest: {nearestSafePlaceName}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
