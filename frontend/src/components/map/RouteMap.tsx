import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  CircleMarker,
  MapContainer,
  Polyline,
  Popup,
  TileLayer,
  useMap,
} from 'react-leaflet';
import L from 'leaflet';
import { Maximize2, Minimize2 } from 'lucide-react';
import { HeatmapPoint, RouteItem, SafeStopItem } from '@/types/routing';
import { HeatmapLayer } from '@/components/map/HeatmapLayer';
import { RiskBadge } from '@/components/ui/RiskBadge';
import { formatDuration, formatLocalEta, formatMiles } from '@/utils/formatters';

interface RouteMapProps {
  routes: RouteItem[];
  selectedRouteId: string | null;
  selectedCheckpointId: string | null;
  onSelectRoute: (routeId: string) => void;
  onSelectCheckpoint: (checkpointId: string) => void;
  heatmapPoints: HeatmapPoint[];
  showHeatmap: boolean;
  safeStops?: SafeStopItem[];
}

const FitBoundsHelper: React.FC<{ routes: RouteItem[] }> = ({ routes }) => {
  const map = useMap();

  useEffect(() => {
    const allPoints: [number, number][] = [];
    routes.forEach((r) => r.geometry.forEach((pt) => allPoints.push(pt)));
    if (allPoints.length >= 2) {
      const bounds = L.latLngBounds(allPoints);
      map.flyToBounds(bounds, { padding: [40, 40], duration: 0.75 });
    }
  }, [map, routes]);

  return null;
};

const PanToCheckpointHelper: React.FC<{
  selectedRoute: RouteItem | null;
  selectedCheckpointId: string | null;
}> = ({ selectedRoute, selectedCheckpointId }) => {
  const map = useMap();

  useEffect(() => {
    if (!selectedRoute || !selectedCheckpointId) return;
    const cp = selectedRoute.checkpoints.find((c) => c.id === selectedCheckpointId);
    if (cp) {
      map.panTo([cp.lat, cp.lon], { animate: true });
    }
  }, [map, selectedRoute, selectedCheckpointId]);

  return null;
};

const ROUTE_PALETTE = ['#1a73e8', '#7C3AED', '#0D9488'];

export const RouteMap: React.FC<RouteMapProps> = ({
  routes,
  selectedRouteId,
  selectedCheckpointId,
  onSelectRoute,
  onSelectCheckpoint,
  heatmapPoints,
  showHeatmap,
  safeStops = [],
}) => {
  const containerRef = useRef<HTMLDivElement>(null);
  const [isFullscreen, setIsFullscreen] = useState(false);

  const selectedRoute = useMemo(
    () => routes.find((r) => r.id === selectedRouteId) || routes[0] || null,
    [routes, selectedRouteId]
  );

  const toggleFullscreen = async () => {
    if (!containerRef.current) return;
    if (!document.fullscreenElement) {
      await containerRef.current.requestFullscreen?.();
      setIsFullscreen(true);
    } else {
      await document.exitFullscreen?.();
      setIsFullscreen(false);
    }
  };

  useEffect(() => {
    const handler = () => setIsFullscreen(Boolean(document.fullscreenElement));
    document.addEventListener('fullscreenchange', handler);
    return () => document.removeEventListener('fullscreenchange', handler);
  }, []);

  const defaultCenter: [number, number] =
    routes[0]?.geometry[0] ?? [20.5937, 78.9629];

  return (
    <div
      ref={containerRef}
      className="relative overflow-hidden rounded-2xl border border-[#dadce0] bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900"
      aria-label="Interactive Route and Weather Map"
    >
      <div className="h-[440px] w-full bg-white sm:h-[520px]">
        <MapContainer
          center={defaultCenter}
          zoom={routes.length ? 6 : 5}
          scrollWheelZoom
          className="h-full w-full bg-white"
        >
          <TileLayer
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
            url={
              import.meta.env.VITE_MAP_TILE_URL ||
              'https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png'
            }
          />
          <FitBoundsHelper routes={routes} />
          <PanToCheckpointHelper
            selectedRoute={selectedRoute}
            selectedCheckpointId={selectedCheckpointId}
          />
          <HeatmapLayer points={heatmapPoints} visible={showHeatmap} />

          {/* Draw non-selected routes underneath, selected route highlighted on top */}
          {[...routes]
            .sort((a, b) => (a.id === selectedRoute?.id ? 1 : b.id === selectedRoute?.id ? -1 : 0))
            .map((route) => {
              const isSelected = route.id === selectedRoute?.id;
              const baseColor = route.is_recommended
                ? '#16A34A'
                : ROUTE_PALETTE[route.route_index % ROUTE_PALETTE.length];

              return (
                <React.Fragment key={route.id}>
                  {/* Outer halo for Google Maps-style selection emphasis */}
                  {isSelected && (
                    <Polyline
                      positions={route.geometry}
                      pathOptions={{
                        color: '#1a73e8',
                        weight: 11,
                        opacity: 0.28,
                      }}
                    />
                  )}
                  <Polyline
                    positions={route.geometry}
                    eventHandlers={{
                      click: () => onSelectRoute(route.id),
                    }}
                    pathOptions={{
                      color: isSelected ? route.risk_summary.max_risk_color || baseColor : baseColor,
                      weight: isSelected ? 6 : 4,
                      opacity: isSelected ? 0.95 : 0.5,
                      dashArray: isSelected ? undefined : '6 6',
                    }}
                  >
                    <Popup>
                      <div className="space-y-1 text-xs">
                        <p className="font-bold">
                          #{route.rank} {route.name}
                        </p>
                        <p>
                          {formatMiles(route.distance_miles)} •{' '}
                          {formatDuration(route.traffic_duration_seconds || route.duration_seconds)}
                        </p>
                        <p>Peak Risk: {route.risk_summary.max_risk_level}</p>
                      </div>
                    </Popup>
                  </Polyline>
                </React.Fragment>
              );
            })}

          {/* Safe Pull-Over Truck Stops */}
          {safeStops.map((stop, idx) => (
            <CircleMarker
              key={`${stop.name}-${idx}`}
              center={[stop.lat, stop.lon]}
              radius={7}
              pathOptions={{
                color: '#1a73e8',
                fillColor: '#ffffff',
                fillOpacity: 1,
                weight: 3,
              }}
            >
              <Popup>
                <div className="space-y-1 text-xs">
                  <p className="font-bold text-[#1a73e8]">{stop.name}</p>
                  <p>{stop.category}</p>
                  <p className="text-[#5f6368]">{stop.distance_miles.toFixed(1)} mi from checkpoint</p>
                </div>
              </Popup>
            </CircleMarker>
          ))}

          {/* Checkpoint markers for the currently selected route */}
          {selectedRoute?.checkpoints.map((cp) => {
            const isSelectedCp = cp.id === selectedCheckpointId;
            return (
              <CircleMarker
                key={cp.id}
                center={[cp.lat, cp.lon]}
                radius={isSelectedCp ? 9 : 6}
                eventHandlers={{
                  click: () => onSelectCheckpoint(cp.id),
                }}
                pathOptions={{
                  color: '#FFFFFF',
                  weight: isSelectedCp ? 3 : 2,
                  fillColor: cp.risk.color_hex,
                  fillOpacity: 1,
                }}
              >
                <Popup>
                  <div className="min-w-[200px] space-y-1.5 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-bold">
                        Mile {cp.distance_from_origin_miles.toFixed(1)}
                      </span>
                      <RiskBadge level={cp.risk.risk_level} score={cp.risk.risk_score} size="sm" />
                    </div>
                    <p className="text-slate-600">
                      ETA: {formatLocalEta(cp.eta_local_iso, cp.timezone_name)} ({cp.timezone_name})
                    </p>
                    {cp.weather && (
                      <div className="border-t border-slate-200 pt-1.5 space-y-0.5">
                        <p>
                          {cp.weather.temperature_f.toFixed(0)}°F • {cp.weather.condition_label}
                        </p>
                        <p>
                          Wind: {cp.weather.wind_speed_mph.toFixed(1)} mph (gust{' '}
                          {cp.weather.wind_gust_mph.toFixed(0)})
                        </p>
                        <p>
                          Rain: {cp.weather.rain_in_hr.toFixed(2)} in/hr • Snow:{' '}
                          {cp.weather.snow_in_hr.toFixed(2)} in/hr
                        </p>
                      </div>
                    )}
                    {cp.risk.load_rule_triggered && (
                      <p className="font-semibold text-red-700">{cp.risk.load_rule_triggered}</p>
                    )}
                  </div>
                </Popup>
              </CircleMarker>
            );
          })}
        </MapContainer>
      </div>

      {/* Fullscreen button */}
      <button
        type="button"
        onClick={toggleFullscreen}
        aria-label={isFullscreen ? 'Exit fullscreen map' : 'Enter fullscreen map'}
        className="absolute right-3 top-3 z-[400] rounded-lg border border-slate-200 bg-white/95 p-2 text-slate-700 shadow-md backdrop-blur hover:bg-white dark:border-slate-700 dark:bg-slate-900/95 dark:text-slate-200"
      >
        {isFullscreen ? <Minimize2 className="h-4 w-4" /> : <Maximize2 className="h-4 w-4" />}
      </button>

      {/* Legend */}
      <div
        aria-label="Map Risk Legend"
        className="absolute bottom-3 left-3 z-[400] flex flex-wrap items-center gap-2.5 rounded-xl border border-slate-200 bg-white/95 px-3 py-2 text-[11px] font-semibold shadow-md backdrop-blur dark:border-slate-700 dark:bg-slate-900/95"
      >
        <span className="flex items-center gap-1">
          <span className="h-2.5 w-2.5 rounded-full bg-[#16A34A]" /> Low
        </span>
        <span className="flex items-center gap-1">
          <span className="h-2.5 w-2.5 rounded-full bg-[#EAB308]" /> Moderate
        </span>
        <span className="flex items-center gap-1">
          <span className="h-2.5 w-2.5 rounded-full bg-[#F97316]" /> High
        </span>
        <span className="flex items-center gap-1">
          <span className="h-2.5 w-2.5 rounded-full bg-[#DC2626]" /> Severe
        </span>
        <span className="flex items-center gap-1">
          <span className="h-2.5 w-2.5 rounded-full bg-[#7F1D1D]" /> No Travel
        </span>
      </div>
    </div>
  );
};
