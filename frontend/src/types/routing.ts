export type RiskLevel = 'Low' | 'Moderate' | 'High' | 'Severe' | 'No Travel';

export type UserRole = 'Driver' | 'Dispatcher' | 'Admin';

export interface UserProfile {
  id: string;
  username: string;
  email: string;
  role: UserRole;
  fleet_unit_number: string;
  phone_number: string;
  created_at: string;
}

export interface AuthResponse {
  access: string;
  refresh: string;
  user: UserProfile;
}

export interface CheckpointWeather {
  forecast_time_utc: string;
  temperature_f: number;
  wind_speed_mph: number;
  wind_gust_mph: number;
  rain_in_hr: number;
  snow_in_hr: number;
  visibility_miles: number;
  humidity_pct: number;
  condition_code: string;
  condition_label: string;
  provider: string;
}

export interface CheckpointRisk {
  risk_level: RiskLevel;
  risk_score: number;
  color_hex: string;
  wind_risk: RiskLevel;
  rain_risk: RiskLevel;
  snow_risk: RiskLevel;
  load_rule_triggered: string | null;
  reasons: string[];
}

export interface CheckpointItem {
  id: string;
  sequence_index: number;
  distance_from_origin_miles: number;
  segment_miles: number;
  lat: number;
  lon: number;
  eta_utc: string;
  eta_local_iso: string;
  timezone_name: string;
  risk: CheckpointRisk;
  weather: CheckpointWeather | null;
}

export interface RiskSummary {
  low_miles: number;
  moderate_miles: number;
  high_miles: number;
  severe_miles: number;
  no_travel_miles: number;
  average_risk_score: number;
  max_risk_level: RiskLevel;
  max_risk_color: string;
}

export interface RouteItem {
  id: string;
  route_index: number;
  rank: number;
  is_recommended: boolean;
  name: string;
  summary: string;
  provider: string;
  distance_miles: number;
  duration_seconds: number;
  traffic_duration_seconds: number;
  geometry: [number, number][];
  risk_summary: RiskSummary;
  checkpoints: CheckpointItem[];
}

export interface TripRecommendation {
  id: string;
  recommended_route_id: string;
  explanation: string;
  has_no_travel_warning: boolean;
  load_weight_lbs: number;
}

export interface TripResponse {
  id: string;
  user_id: string | null;
  origin: {
    query: string;
    label: string;
    lat: number;
    lon: number;
  };
  destination: {
    query: string;
    label: string;
    lat: number;
    lon: number;
  };
  departure_time_utc: string;
  load_weight_lbs: number;
  checkpoint_interval_miles: number;
  expected_speed_mph: number | null;
  created_at: string;
  routes: RouteItem[];
  recommendation: TripRecommendation | null;
}

export interface TripSummaryItem {
  id: string;
  origin_query: string;
  origin_label: string;
  destination_query: string;
  destination_label: string;
  departure_time_utc: string;
  load_weight_lbs: number;
  checkpoint_interval_miles: number;
  created_at: string;
  recommended_route_id: string | null;
  recommended_route_name: string | null;
  max_risk_level: RiskLevel | null;
  has_no_travel_warning: boolean;
}

export interface CoordinateInput {
  lat: number;
  lon: number;
}

export interface PlanRoutePayload {
  origin: string;
  destination: string;
  waypoints?: string[];
  origin_coords?: CoordinateInput | null;
  destination_coords?: CoordinateInput | null;
  departure_time: string;
  load_weight_lbs: number;
  checkpoint_interval_miles: 10 | 25 | 50;
  expected_speed_mph?: number | null;
  avoid_tolls?: boolean;
  routing_provider?: string;
  weather_provider?: string;
}

export interface HeatmapPoint {
  lat: number;
  lon: number;
  intensity: number;
  wind_speed_mph: number;
  rain_in_hr: number;
  snow_in_hr: number;
  temperature_f: number;
  risk_level: RiskLevel;
  color_hex: string;
  timestamp_utc: string;
}

export interface HeatmapFrame {
  hour_offset: number;
  timestamp_utc: string;
  points: HeatmapPoint[];
}

export interface HeatmapResponse {
  provider: string;
  start_time_utc: string;
  hours: number;
  frames: HeatmapFrame[];
}

export interface AuditLogEntry {
  id: string;
  username: string;
  action: string;
  resource_type: string;
  resource_id: string;
  ip_address: string | null;
  correlation_id: string;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface DepartureWindowItem {
  offset_hours: number;
  departure_time_utc: string;
  recommended_route_name: string;
  max_risk_level: RiskLevel;
  max_risk_color: string;
  average_risk_score: number;
  severe_or_no_travel_miles: number;
  high_miles: number;
  is_safe_window: boolean;
}

export interface DepartureWindowsResponse {
  origin: string;
  destination: string;
  base_departure_time_utc: string;
  earliest_safe_departure_utc: string | null;
  best_window: DepartureWindowItem;
  windows: DepartureWindowItem[];
}

export interface SafeStopItem {
  name: string;
  category: string;
  lat: number;
  lon: number;
  distance_miles: number;
}

export interface SafeStopsResponse {
  lat: number;
  lon: number;
  source: string;
  stops: SafeStopItem[];
}

export interface GeocodeSuggestion {
  label: string;
  lat: number;
  lon: number;
  place_type: string;
}
