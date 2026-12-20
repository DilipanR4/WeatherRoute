import { describe, expect, it } from 'vitest';
import { formatDuration, formatMiles, RISK_BADGE_STYLES } from '@/utils/formatters';
import {
  buildDriverShareText,
  estimateFuelAndWeatherEta,
  simulateCheckpointRisk,
} from '@/utils/exportDispatch';
import { ApiConfigurationError, getApiConfigState, resolveApiBaseUrl } from '@/services/apiClient';
import { useRoutingStore } from '@/store/useRoutingStore';
import { CheckpointItem, RouteItem } from '@/types/routing';

const makeCheckpoint = (overrides: Partial<CheckpointItem['weather']> = {}): CheckpointItem => ({
  id: 'cp-1',
  sequence_index: 0,
  distance_from_origin_miles: 25,
  segment_miles: 25,
  lat: 18.75,
  lon: 73.4,
  eta_utc: '2026-12-19T10:00:00Z',
  eta_local_iso: '2026-12-19T15:30:00+05:30',
  timezone_name: 'Asia/Kolkata',
  weather: {
    forecast_time_utc: '2026-12-19T10:00:00Z',
    temperature_f: 72,
    wind_speed_mph: 12,
    wind_gust_mph: 18,
    rain_in_hr: 0,
    snow_in_hr: 0,
    visibility_miles: 10,
    humidity_pct: 55,
    condition_code: '0',
    condition_label: 'Clear Sky',
    provider: 'open_meteo',
    ...overrides,
  },
  risk: {
    risk_level: 'Low',
    risk_score: 10,
    color_hex: '#16A34A',
    wind_risk: 'Low',
    rain_risk: 'Low',
    snow_risk: 'Low',
    load_rule_triggered: null,
    reasons: [],
  },
});

describe('Formatters and Zustand Store', () => {
  it('formats durations and miles accurately', () => {
    expect(formatDuration(5400)).toBe('1h 30m');
    expect(formatMiles(102.46)).toBe('102.5 mi');
    expect(RISK_BADGE_STYLES['No Travel'].hex).toBe('#7F1D1D');
  });

  it('clamps forecast hour offset between 0 and 47', () => {
    useRoutingStore.getState().setForecastHourOffset(99);
    expect(useRoutingStore.getState().forecastHourOffset).toBe(47);
    useRoutingStore.getState().setForecastHourOffset(-5);
    expect(useRoutingStore.getState().forecastHourOffset).toBe(0);
  });

  it('simulates black ice, fog whiteout, and light-trailer rollover rules', () => {
    const ice = simulateCheckpointRisk(makeCheckpoint({ temperature_f: 30, rain_in_hr: 0.05 }), 25000);
    expect(ice.level).toBe('High');
    expect(ice.rule).toContain('Black Ice');

    const fog = simulateCheckpointRisk(makeCheckpoint({ visibility_miles: 0.15 }), 25000);
    expect(fog.level).toBe('No Travel');
    expect(fog.rule).toContain('Whiteout');

    const light = simulateCheckpointRisk(makeCheckpoint({ wind_speed_mph: 40 }), 10000);
    expect(light.level).toBe('Severe');
    expect(light.rule).toContain('Light/Empty');
  });

  it('estimates fuel burn, weather-adjusted ETA, and driver share text', () => {
    const route: RouteItem = {
      id: 'r-1',
      route_index: 0,
      rank: 1,
      is_recommended: true,
      name: 'Route A: Expressway',
      summary: '98 mi',
      provider: 'osrm',
      distance_miles: 100,
      duration_seconds: 6000,
      traffic_duration_seconds: 6000,
      geometry: [[19.07, 72.87], [18.52, 73.85]],
      risk_summary: {
        low_miles: 50,
        moderate_miles: 0,
        high_miles: 50,
        severe_miles: 0,
        no_travel_miles: 0,
        average_risk_score: 35,
        max_risk_level: 'High',
        max_risk_color: '#F97316',
      },
      checkpoints: [
        makeCheckpoint({ wind_speed_mph: 10 }),
        { ...makeCheckpoint({ wind_speed_mph: 38 }), risk: { ...makeCheckpoint().risk, risk_level: 'High' } },
      ],
    };

    const est = estimateFuelAndWeatherEta(route, 38000);
    expect(est.weatherDelayMinutes).toBeGreaterThan(0);
    expect(est.estimatedLiters).toBeGreaterThan(0);
    expect(est.estimatedCostInr).toBeGreaterThan(0);

    const share = buildDriverShareText(route, 'Mumbai', 'Pune', 38000, ['Lonavala'], 'Khalapur Plaza');
    expect(share).toContain('Mumbai -> Pune');
    expect(share).toContain('Lonavala');
    expect(share).toContain('Khalapur Plaza');
  });

  it('validates and normalizes VITE_API_BASE_URL', () => {
    expect(resolveApiBaseUrl('https://api.example.com/', true)).toBe('https://api.example.com');
    expect(resolveApiBaseUrl('api.example.com', true)).toBe('https://api.example.com');
    expect(() => resolveApiBaseUrl('', true)).toThrow(ApiConfigurationError);
    expect(() => resolveApiBaseUrl('/auth', true)).toThrow(/relative paths/);
  });

  it('returns non-throwing config state when VITE_API_BASE_URL is missing in production', () => {
    const prodMissing = getApiConfigState('', true);
    expect(prodMissing.isValid).toBe(false);
    expect(prodMissing.baseUrl).toBe('');
    expect(prodMissing.error).toContain('VITE_API_BASE_URL');

    const prodValid = getApiConfigState('https://my-backend.up.railway.app/', true);
    expect(prodValid.isValid).toBe(true);
    expect(prodValid.baseUrl).toBe('https://my-backend.up.railway.app');
    expect(prodValid.error).toBeNull();

    const devFallback = getApiConfigState('', false);
    expect(devFallback.isValid).toBe(true);
    expect(devFallback.baseUrl).toBe('http://localhost:8000');
    expect(devFallback.error).toBeNull();
  });
});
