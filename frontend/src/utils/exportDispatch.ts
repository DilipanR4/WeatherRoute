import { CheckpointItem, RiskLevel, RouteItem } from '@/types/routing';

const RISK_COLORS: Record<RiskLevel, string> = {
  Low: '#16A34A',
  Moderate: '#EAB308',
  High: '#F97316',
  Severe: '#DC2626',
  'No Travel': '#7F1D1D',
};

const RISK_RANK: Record<RiskLevel, number> = {
  Low: 0,
  Moderate: 1,
  High: 2,
  Severe: 3,
  'No Travel': 4,
};

function maxRisk(a: RiskLevel, b: RiskLevel): RiskLevel {
  return RISK_RANK[a] >= RISK_RANK[b] ? a : b;
}

/**
 * Client-side mirror of backend RiskEngine rules for instant "What-If" cargo weight simulation.
 */
export function simulateCheckpointRisk(
  cp: CheckpointItem,
  loadWeightLbs: number
): { level: RiskLevel; color: string; rule: string | null } {
  const weather = cp.weather;
  if (!weather) {
    return { level: cp.risk.risk_level, color: cp.risk.color_hex, rule: cp.risk.load_rule_triggered };
  }
  const wind = weather.wind_speed_mph;
  const rain = weather.rain_in_hr;
  const snow = weather.snow_in_hr;
  const temp = weather.temperature_f;
  const vis = weather.visibility_miles;

  const windRisk: RiskLevel =
    wind < 25 ? 'Low' : wind < 35 ? 'Moderate' : wind < 45 ? 'High' : wind < 55 ? 'Severe' : 'No Travel';
  const rainRisk: RiskLevel =
    rain < 0.1 ? 'Low' : rain < 0.25 ? 'Moderate' : rain < 0.5 ? 'High' : rain <= 1.0 ? 'Severe' : 'No Travel';
  const snowRisk: RiskLevel =
    snow < 0.5 ? 'Low' : snow < 1.0 ? 'Moderate' : snow < 2.0 ? 'High' : snow <= 3.0 ? 'Severe' : 'No Travel';

  let overall = maxRisk(windRisk, maxRisk(rainRisk, snowRisk));
  let rule: string | null = null;

  if (temp <= 32 && rain > 0) {
    overall = maxRisk(overall, rain >= 0.25 ? 'Severe' : 'High');
    rule = `Black Ice Risk (${temp.toFixed(0)}°F + rain)`;
  }
  if (vis < 0.25) {
    overall = 'No Travel';
    rule = `Whiteout / Dense Fog (${vis.toFixed(2)} mi)`;
  } else if (vis < 1.0) {
    overall = maxRisk(overall, 'High');
  }

  if (wind >= 55) {
    overall = 'No Travel';
    rule = '55+ mph wind: Always No Travel';
  } else if (wind >= 45 && loadWeightLbs > 30_000) {
    overall = 'No Travel';
    rule = '45–54 mph wind & >30,000 lbs -> No Travel';
  } else if (wind >= 35 && wind < 45 && loadWeightLbs > 40_000) {
    overall = maxRisk(overall, 'Severe');
    rule = '35–44 mph wind & >40,000 lbs -> Severe';
  } else if (loadWeightLbs > 0 && loadWeightLbs < 15_000 && wind >= 38) {
    overall = maxRisk(overall, 'Severe');
    rule = 'Light/Empty trailer (<15,000 lbs) rollover risk -> Severe';
  }

  return { level: overall, color: RISK_COLORS[overall], rule };
}

function escapeXml(value: string): string {
  return value
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&apos;');
}

export function exportRouteAsGpx(route: RouteItem, origin: string, destination: string): void {
  const waypoints = route.checkpoints
    .map(
      (cp) =>
        `  <wpt lat="${cp.lat}" lon="${cp.lon}">\n    <name>${escapeXml(
          `Mile ${cp.distance_from_origin_miles.toFixed(0)} - ${cp.risk.risk_level}`
        )}</name>\n    <desc>${escapeXml(
          `${cp.weather?.condition_label ?? 'Forecast'}, Wind ${
            cp.weather ? cp.weather.wind_speed_mph.toFixed(0) : '0'
          } mph, ETA ${cp.eta_local_iso}`
        )}</desc>\n  </wpt>`
    )
    .join('\n');

  const trackPoints = route.geometry
    .map(([lat, lon]) => `      <trkpt lat="${lat}" lon="${lon}"></trkpt>`)
    .join('\n');

  const gpx = `<?xml version="1.0" encoding="UTF-8"?>
<gpx version="1.1" creator="Weather-Aware Truck Routing" xmlns="http://www.topografix.com/GPX/1/1">
  <metadata>
    <name>${escapeXml(`${origin} to ${destination} (${route.name})`)}</name>
  </metadata>
${waypoints}
  <trk>
    <name>${escapeXml(route.name)}</name>
    <trkseg>
${trackPoints}
    </trkseg>
  </trk>
</gpx>`;

  const blob = new Blob([gpx], { type: 'application/gpx+xml;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = `dispatch-${route.name.toLowerCase().replace(/[^a-z0-9]+/g, '-')}.gpx`;
  document.body.appendChild(anchor);
  anchor.click();
  document.body.removeChild(anchor);
  URL.revokeObjectURL(url);
}

export interface FuelAndWeatherEtaEstimate {
  baseDurationSeconds: number;
  weatherAdjustedDurationSeconds: number;
  weatherDelayMinutes: number;
  effectiveMpg: number;
  estimatedGallons: number;
  estimatedLiters: number;
  estimatedCostInr: number;
  estimatedCostUsd: number;
}

const SPEED_FACTOR_BY_RISK: Record<RiskLevel, number> = {
  Low: 1.0,
  Moderate: 0.92,
  High: 0.82,
  Severe: 0.68,
  'No Travel': 0.5,
};

/**
 * Estimate weather-adjusted transit duration and heavy-truck fuel consumption.
 */
export function estimateFuelAndWeatherEta(
  route: RouteItem,
  loadWeightLbs: number
): FuelAndWeatherEtaEstimate {
  const baseSeconds = route.traffic_duration_seconds || route.duration_seconds;
  const totalDistance = Math.max(1, route.distance_miles);

  let weightedFactor = 0;
  let coveredMiles = 0;
  for (const cp of route.checkpoints) {
    const seg = Math.max(0, cp.segment_miles);
    weightedFactor += seg * (SPEED_FACTOR_BY_RISK[cp.risk.risk_level] ?? 1.0);
    coveredMiles += seg;
  }
  const avgSpeedFactor = coveredMiles > 0 ? weightedFactor / coveredMiles : 1.0;
  const adjustedSeconds = Math.round(baseSeconds / Math.max(0.45, avgSpeedFactor));
  const weatherDelayMinutes = Math.max(0, Math.round((adjustedSeconds - baseSeconds) / 60));

  // Heavy truck MPG baseline (~6.8 mpg empty/light, ~5.6 mpg at 80k lbs) + weather drag
  const weightPenalty = Math.min(1.3, (loadWeightLbs / 80_000) * 1.2);
  const weatherDrag = (1.0 - avgSpeedFactor) * 1.5;
  const effectiveMpg = Math.max(4.0, Number((6.8 - weightPenalty - weatherDrag).toFixed(2)));
  const estimatedGallons = Number((totalDistance / effectiveMpg).toFixed(1));
  const estimatedLiters = Number((estimatedGallons * 3.78541).toFixed(1));

  return {
    baseDurationSeconds: baseSeconds,
    weatherAdjustedDurationSeconds: adjustedSeconds,
    weatherDelayMinutes,
    effectiveMpg,
    estimatedGallons,
    estimatedLiters,
    estimatedCostInr: Math.round(estimatedLiters * 92),
    estimatedCostUsd: Number((estimatedGallons * 3.85).toFixed(2)),
  };
}

export function buildDriverShareText(
  route: RouteItem,
  origin: string,
  destination: string,
  loadWeightLbs: number,
  waypoints: string[] = [],
  safeStopLabel?: string
): string {
  const est = estimateFuelAndWeatherEta(route, loadWeightLbs);
  const hrs = Math.floor(est.weatherAdjustedDurationSeconds / 3600);
  const mins = Math.round((est.weatherAdjustedDurationSeconds % 3600) / 60);
  const etaText = hrs > 0 ? `${hrs}h ${mins}m` : `${mins}m`;
  const stopsText = waypoints.filter(Boolean).length
    ? `\nStops: ${waypoints.filter(Boolean).join(' -> ')}`
    : '';
  const safeStopLine = safeStopLabel ? `\nRecommended Safe Pull-Over: ${safeStopLabel}` : '';

  return [
    `*DISPATCH SAFETY BRIEF*`,
    `Corridor: ${origin} -> ${destination}${stopsText}`,
    `Route: ${route.name} (${route.distance_miles.toFixed(1)} mi)`,
    `Load Weight: ${loadWeightLbs.toLocaleString()} lbs`,
    `Peak Risk: ${route.risk_summary.max_risk_level} (Avg ${route.risk_summary.average_risk_score.toFixed(0)}/100)`,
    `Weather-Adjusted ETA: ${etaText}${est.weatherDelayMinutes > 0 ? ` (+${est.weatherDelayMinutes}m weather delay)` : ''}`,
    `Est. Fuel: ${est.estimatedLiters} L (~Rs ${est.estimatedCostInr.toLocaleString()})`,
    safeStopLine,
  ]
    .filter(Boolean)
    .join('\n');
}
