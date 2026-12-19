import React from 'react';
import { CircleMarker, Tooltip } from 'react-leaflet';
import { HeatmapPoint } from '@/types/routing';

interface HeatmapLayerProps {
  points: HeatmapPoint[];
  visible: boolean;
}

export const HeatmapLayer: React.FC<HeatmapLayerProps> = ({ points, visible }) => {
  if (!visible || points.length === 0) return null;

  return (
    <>
      {points.map((pt, idx) => {
        const radius = 26 + pt.intensity * 30;
        const opacity = 0.18 + pt.intensity * 0.42;
        return (
          <CircleMarker
            key={`${pt.lat}-${pt.lon}-${pt.timestamp_utc}-${idx}`}
            center={[pt.lat, pt.lon]}
            radius={radius}
            pathOptions={{
              color: pt.color_hex,
              fillColor: pt.color_hex,
              fillOpacity: opacity,
              weight: 0,
            }}
          >
            <Tooltip direction="top" opacity={0.95}>
              <div className="text-xs">
                <p className="font-bold">
                  {pt.risk_level} Weather Zone ({pt.temperature_f.toFixed(0)}°F)
                </p>
                <p>Wind: {pt.wind_speed_mph.toFixed(1)} mph</p>
                <p>
                  Rain: {pt.rain_in_hr.toFixed(2)} in/hr • Snow: {pt.snow_in_hr.toFixed(2)} in/hr
                </p>
              </div>
            </Tooltip>
          </CircleMarker>
        );
      })}
    </>
  );
};
