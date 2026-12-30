/** Shared API types mirroring the Django REST responses. */

export type RiskLevel = "low" | "moderate" | "high" | "severe" | "no_travel";

export type RecommendationStatus = "recommended" | "no_safe_route";

export interface HealthResponse {
  status: "ok" | "degraded" | string;
  time: string;
  database: "ok" | "unavailable" | string;
  providers: {
    routing: string;
    geocoding: string;
    weather: string;
  };
  configured: {
    routing_api_key: boolean;
    geocoding_api_key: boolean;
    weather_api_key: boolean;
  };
  forecast_days: number;
}

export interface TripLocation {
  query: string | null;
  label: string;
  latitude: number;
  longitude: number;
  geocoded: boolean;
}

export type CoordinateInput = {
  latitude: number;
  longitude: number;
  label?: string;
};

export type LocationInput = string | CoordinateInput;

export interface CreateTripRequest {
  origin: LocationInput;
  destination: LocationInput;
  departure_time: string;
  load_weight_lbs: number;
  checkpoint_interval_miles: number;
}

export interface RiskSummary {
  risk_miles: Record<RiskLevel, number>;
  checkpoint_counts: Record<RiskLevel, number>;
  total_checkpoints: number;
  average_risk_score: number;
  max_risk_level: RiskLevel;
  max_risk_score: number;
  total_distance_miles: number;
  duration_seconds: number;
  duration_minutes: number;
  eta: string;
  weather_data_complete: boolean;
  missing_weather_checkpoints: number;
  load_rule_adjusted_checkpoints: number;
  total_represented_miles: number;
}

export interface CheckpointWeather {
  status: string;
  available: boolean;
  forecast_time: string | null;
  wind_speed_mph: number | null;
  rain_inches_per_hour: number | null;
  snow_inches_per_hour: number | null;
  weather_code: number | null;
}

export interface CheckpointRisk {
  risk_level: RiskLevel;
  risk_score: number;
  base_risk_level: RiskLevel;
  wind_risk: RiskLevel | null;
  wind_risk_with_load: RiskLevel | null;
  rain_risk: RiskLevel | null;
  snow_risk: RiskLevel | null;
  load_rule_applied: string | null;
  risk_basis: string[];
  base_risk_basis: string[];
}

export interface Checkpoint {
  sequence: number;
  distance_from_origin_miles: number;
  segment_length_miles: number;
  latitude: number;
  longitude: number;
  estimated_arrival_time: string;
  is_destination: boolean;
  weather: CheckpointWeather;
  risk: CheckpointRisk;
}

export interface RouteGeometry {
  type: "LineString";
  coordinates: [number, number][];
}

export interface RouteBounds {
  min_latitude: number;
  min_longitude: number;
  max_latitude: number;
  max_longitude: number;
}

export interface Route {
  id: string;
  label: string;
  alternative_index: number;
  provider_route_id: string;
  rank: number | null;
  is_recommended: boolean;
  has_no_travel_conditions: boolean;
  distance_miles: number;
  duration_seconds: number;
  duration_minutes: number;
  eta: string;
  bounds: RouteBounds;
  geometry: RouteGeometry;
  encoded_polyline: string;
  provider_summary: Record<string, unknown>;
  risk_summary: RiskSummary;
  checkpoints: Checkpoint[];
}

export interface RouteRanking {
  route_id: string;
  label: string;
  alternative_index: number;
  rank: number;
  eligible: boolean;
  priority_group: string;
  is_recommended: boolean;
}

export interface ComparisonMetrics {
  severe_miles: number;
  high_miles: number;
  average_risk_score: number;
  duration_minutes: number;
  no_travel_miles: number;
}

export interface RouteComparison {
  route_id: string;
  label: string;
  rank: number;
  eligible: boolean;
  has_no_travel_conditions: boolean;
  is_recommended: boolean;
  metrics: ComparisonMetrics;
  delta_vs_recommended: Record<string, number> | null;
  comparison_summary: string;
}

export interface RecommendationPayload {
  status: RecommendationStatus | string;
  available: boolean;
  recommended_route_id: string | null;
  recommended_route_label: string | null;
  decided_by: string | null;
  reason: string;
  criteria: string[];
  no_travel_route_ids: string[];
  all_routes_have_no_travel: boolean;
  rankings: RouteRanking[];
  comparisons: RouteComparison[];
}

export interface Assumption {
  id: string;
  title: string;
  decision: string;
}

export interface AnalysisWeatherMetadata {
  provider: string;
  forecast_horizon_days: number;
  checkpoints_with_missing_weather: number;
  load_rule_adjusted_checkpoints: number;
}

export interface AnalysisHeatmapMetadata {
  status?: string;
  cell_count?: number;
  built_during?: string;
  forecast_horizon_hours?: number;
  error_code?: string;
  message?: string;
}

export interface AnalysisMetadata {
  methodology_version?: string;
  alternatives_requested?: number;
  alternatives_returned?: number;
  provider_limitations?: string[];
  checkpoint_counts_by_route?: Record<string, number>;
  total_checkpoints?: number;
  weather?: AnalysisWeatherMetadata;
  heatmap?: AnalysisHeatmapMetadata;
}

export interface TripSummary {
  id: string;
  status: string;
  origin: TripLocation;
  destination: TripLocation;
  departure_time: string;
  load_weight_lbs: number;
  checkpoint_interval_miles: number;
  recommendation_status: string;
  recommended_route_id: string | null;
  recommended_route_label: string | null;
  route_count: number;
  created_at: string;
  updated_at: string;
}

export interface TripDetail extends TripSummary {
  routes: Route[];
  recommendation: RecommendationPayload;
  providers: {
    routing?: string | null;
    routing_profile?: string | null;
    geocoding?: string;
    weather?: string;
  };
  analysis_metadata: AnalysisMetadata;
  assumptions: Assumption[];
  methodology_version: string;
}

export interface PaginatedResponse<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export type TripsPage = PaginatedResponse<TripSummary>;

export interface HeatmapRisk {
  risk_level: RiskLevel;
  risk_score: number;
  base_risk_level: RiskLevel;
  wind_risk: RiskLevel | null;
  wind_risk_with_load: RiskLevel | null;
  rain_risk: RiskLevel | null;
  snow_risk: RiskLevel | null;
  load_rule_applied: string | null;
  risk_basis: string[];
}

export interface HeatmapWeather {
  wind_speed_mph: number;
  rain_inches_per_hour: number;
  snow_inches_per_hour: number;
  weather_code: number | null;
}

export interface HeatmapHour {
  hour_offset: number;
  forecast_time: string | null;
  weather_status: string;
  weather: HeatmapWeather | null;
  risk: HeatmapRisk;
}

export interface HeatmapCell {
  cell_id: string;
  cell_key: string;
  latitude: number;
  longitude: number;
  hours: HeatmapHour[];
}

export interface HeatmapResponse {
  trip_id: string;
  base_time: string;
  forecast_horizon_hours: number;
  hour_offsets: number[];
  load_weight_lbs: number;
  cell_count: number;
  risk_legend: { risk_level: RiskLevel; score: number }[];
  selection: null;
  cells: HeatmapCell[];
}

export interface ForecastCell {
  cell_id: string;
  cell_key: string;
  latitude: number;
  longitude: number;
  hour_offset: number;
  forecast_time: string | null;
  weather_status: string;
  weather: HeatmapWeather | null;
  risk: HeatmapRisk;
}

export interface ForecastSnapshot {
  trip_id: string;
  base_time: string;
  load_weight_lbs: number;
  cell_count: number;
  selection: {
    hour_offset: number;
    target_time: string;
    available_cells: number;
    unavailable_cells: number;
  };
  risk_summary: {
    cells_by_risk_level: Record<RiskLevel, number>;
    available_cells: number;
    unavailable_cells: number;
  };
  cells: ForecastCell[];
}

export interface ApiErrorEnvelope {
  error: {
    code: string;
    message: string;
    details: unknown;
  };
}
