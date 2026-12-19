import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { RiskBadge } from '@/components/ui/RiskBadge';
import { RouteCard } from '@/components/routing/RouteCard';
import { ForecastSlider } from '@/components/map/ForecastSlider';
import { CheckpointTable } from '@/components/routing/CheckpointTable';
import { SummaryPanel } from '@/components/routing/SummaryPanel';
import { CheckpointItem, RouteItem, TripResponse } from '@/types/routing';

const mockCheckpoint: CheckpointItem = {
  id: 'cp-1',
  sequence_index: 0,
  distance_from_origin_miles: 25.0,
  segment_miles: 25.0,
  lat: 40.0,
  lon: -104.9,
  eta_utc: '2026-12-17T15:00:00+00:00',
  eta_local_iso: '2026-12-17T08:00:00-07:00',
  timezone_name: 'America/Denver',
  risk: {
    risk_level: 'Severe',
    risk_score: 82.0,
    color_hex: '#DC2626',
    wind_risk: 'High',
    rain_risk: 'Low',
    snow_risk: 'Low',
    load_rule_triggered: '35-44 mph wind with load 42,000 lbs (>40,000 lbs): Elevated to Severe',
    reasons: ['Wind 40.0 mph (High)'],
  },
  weather: {
    forecast_time_utc: '2026-12-17T15:00:00+00:00',
    temperature_f: 38.0,
    wind_speed_mph: 40.0,
    wind_gust_mph: 49.0,
    rain_in_hr: 0.05,
    snow_in_hr: 0.0,
    visibility_miles: 8.0,
    humidity_pct: 55.0,
    condition_code: '200',
    condition_label: 'Windy',
    provider: 'open_meteo',
  },
};

const mockRoute: RouteItem = {
  id: 'route-1',
  route_index: 0,
  rank: 1,
  is_recommended: true,
  name: 'Route A: I-25 North',
  summary: '102.4 mi via I-25',
  provider: 'osrm',
  distance_miles: 102.4,
  duration_seconds: 5700,
  traffic_duration_seconds: 6000,
  geometry: [
    [39.7392, -104.9903],
    [41.14, -104.8202],
  ],
  risk_summary: {
    low_miles: 77.4,
    moderate_miles: 0,
    high_miles: 0,
    severe_miles: 25.0,
    no_travel_miles: 0,
    average_risk_score: 34.5,
    max_risk_level: 'Severe',
    max_risk_color: '#DC2626',
  },
  checkpoints: [mockCheckpoint],
};

describe('Core Routing & Weather Components', () => {
  it('renders RiskBadge with accessible label and score', () => {
    render(<RiskBadge level="No Travel" score={98} />);
    expect(screen.getByText('No Travel')).toBeInTheDocument();
    expect(screen.getByText('(98)')).toBeInTheDocument();
  });

  it('renders RouteCard and fires selection handler', () => {
    const onSelect = vi.fn();
    render(<RouteCard route={mockRoute} isSelected={false} onSelect={onSelect} />);
    expect(screen.getByText('Route A: I-25 North')).toBeInTheDocument();
    expect(screen.getByText('Safest Recommended Route')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button'));
    expect(onSelect).toHaveBeenCalledWith('route-1');
  });

  it('renders ForecastSlider and updates hour offset', () => {
    const onChangeHour = vi.fn();
    const onToggleHeatmap = vi.fn();
    const onTogglePlay = vi.fn();
    render(
      <ForecastSlider
        hourOffset={5}
        onChangeHour={onChangeHour}
        showHeatmap
        onToggleHeatmap={onToggleHeatmap}
        isPlaying={false}
        onTogglePlay={onTogglePlay}
      />
    );
    const slider = screen.getByLabelText('48-hour weather forecast slider');
    fireEvent.change(slider, { target: { value: '18' } });
    expect(onChangeHour).toHaveBeenCalledWith(18);
    fireEvent.click(screen.getByText('Hide Heatmap'));
    expect(onToggleHeatmap).toHaveBeenCalledWith(false);
  });

  it('filters CheckpointTable by risk level and handles row selection', () => {
    const onSelect = vi.fn();
    render(
      <CheckpointTable
        checkpoints={[mockCheckpoint]}
        selectedCheckpointId={null}
        onSelectCheckpoint={onSelect}
      />
    );
    expect(screen.getByText('25.0 mi')).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('Filter Risk:'), { target: { value: 'Low' } });
    expect(screen.queryByText('25.0 mi')).not.toBeInTheDocument();
  });

  it('renders SummaryPanel with explanation and load weight', () => {
    const trip: TripResponse = {
      id: 'trip-1',
      user_id: null,
      origin: { query: 'Denver, CO', label: 'Denver, CO', lat: 39.73, lon: -104.99 },
      destination: { query: 'Cheyenne, WY', label: 'Cheyenne, WY', lat: 41.14, lon: -104.82 },
      departure_time_utc: '2026-12-17T15:00:00Z',
      load_weight_lbs: 42000,
      checkpoint_interval_miles: 25,
      expected_speed_mph: 58,
      created_at: '2026-12-17T14:00:00Z',
      routes: [mockRoute],
      recommendation: {
        id: 'rec-1',
        recommended_route_id: 'route-1',
        explanation: 'Selected Route A for lowest severe miles.',
        has_no_travel_warning: false,
        load_weight_lbs: 42000,
      },
    };
    render(<SummaryPanel trip={trip} />);
    expect(screen.getByText(/Selected Route A for lowest severe miles/i)).toBeInTheDocument();
    expect(screen.getByText(/42,000 lbs/)).toBeInTheDocument();
  });
});
