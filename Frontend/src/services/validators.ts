import { RISK_ORDER } from "@/constants/risk";
import { ApiError } from "@/services/ApiError";
import type {
  AnalysisMetadata,
  Assumption,
  Checkpoint,
  CheckpointRisk,
  CheckpointWeather,
  ComparisonMetrics,
  HealthResponse,
  HeatmapCell,
  HeatmapHour,
  HeatmapResponse,
  HeatmapRisk,
  RecommendationPayload,
  RiskLevel,
  RiskSummary,
  Route,
  RouteComparison,
  RouteGeometry,
  RouteRanking,
  RouteBounds,
  TripDetail,
  TripLocation,
  TripSummary,
  TripsPage,
} from "@/types/api";

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function invalid(path: string, expected: string): never {
  throw new ApiError({
    code: "invalid_response",
    message: `Unexpected API response at ${path}: expected ${expected}.`,
    kind: "invalid_response",
  });
}

function asRecord(value: unknown, path: string): Record<string, unknown> {
  if (!isRecord(value)) invalid(path, "an object");
  return value;
}

function asArray(value: unknown, path: string): unknown[] {
  if (!Array.isArray(value)) invalid(path, "an array");
  return value;
}

function asString(value: unknown, path: string): string {
  if (typeof value !== "string") invalid(path, "a string");
  return value;
}

function asNumber(value: unknown, path: string): number {
  if (typeof value !== "number" || !Number.isFinite(value)) {
    invalid(path, "a finite number");
  }
  return value;
}

function asBoolean(value: unknown, path: string): boolean {
  if (typeof value !== "boolean") invalid(path, "a boolean");
  return value;
}

function asNullableString(value: unknown, path: string): string | null {
  return value === null ? null : asString(value, path);
}

function asNullableNumber(value: unknown, path: string): number | null {
  return value === null ? null : asNumber(value, path);
}

function asStringArray(value: unknown, path: string): string[] {
  return asArray(value, path).map((item, index) => asString(item, `${path}[${index}]`));
}

function asRiskLevel(value: unknown, path: string): RiskLevel {
  const level = asString(value, path);
  if (!(RISK_ORDER as string[]).includes(level)) invalid(path, "a known risk level");
  return level as RiskLevel;
}

function asNullableRisk(value: unknown, path: string): RiskLevel | null {
  return value === null ? null : asRiskLevel(value, path);
}

function asNumberRecord(value: unknown, path: string): Record<string, number> {
  const record = asRecord(value, path);
  const result: Record<string, number> = {};
  for (const [key, item] of Object.entries(record)) {
    result[key] = asNumber(item, `${path}.${key}`);
  }
  return result;
}

function asRiskNumberRecord(value: unknown, path: string): Record<RiskLevel, number> {
  const record = asRecord(value, path);
  const result = {} as Record<RiskLevel, number>;
  for (const level of RISK_ORDER) {
    result[level] = asNumber(record[level], `${path}.${level}`);
  }
  return result;
}

export function validateHealthResponse(payload: unknown): HealthResponse {
  const root = asRecord(payload, "health");
  asString(root.status, "health.status");
  asString(root.time, "health.time");
  asString(root.database, "health.database");
  const providers = asRecord(root.providers, "health.providers");
  asString(providers.routing, "health.providers.routing");
  asString(providers.geocoding, "health.providers.geocoding");
  asString(providers.weather, "health.providers.weather");
  const configured = asRecord(root.configured, "health.configured");
  asBoolean(configured.routing_api_key, "health.configured.routing_api_key");
  asBoolean(configured.geocoding_api_key, "health.configured.geocoding_api_key");
  asBoolean(configured.weather_api_key, "health.configured.weather_api_key");
  asNumber(root.forecast_days, "health.forecast_days");
  return root as unknown as HealthResponse;
}

function validateTripLocation(value: unknown, path: string): TripLocation {
  const location = asRecord(value, path);
  asNullableString(location.query, `${path}.query`);
  asString(location.label, `${path}.label`);
  asNumber(location.latitude, `${path}.latitude`);
  asNumber(location.longitude, `${path}.longitude`);
  asBoolean(location.geocoded, `${path}.geocoded`);
  return location as unknown as TripLocation;
}

function validateTripSummaryFields(value: unknown, path: string): TripSummary {
  const root = asRecord(value, path);
  asString(root.id, `${path}.id`);
  asString(root.status, `${path}.status`);
  validateTripLocation(root.origin, `${path}.origin`);
  validateTripLocation(root.destination, `${path}.destination`);
  asString(root.departure_time, `${path}.departure_time`);
  asNumber(root.load_weight_lbs, `${path}.load_weight_lbs`);
  asNumber(root.checkpoint_interval_miles, `${path}.checkpoint_interval_miles`);
  asString(root.recommendation_status, `${path}.recommendation_status`);
  asNullableString(root.recommended_route_id, `${path}.recommended_route_id`);
  asNullableString(root.recommended_route_label, `${path}.recommended_route_label`);
  asNumber(root.route_count, `${path}.route_count`);
  asString(root.created_at, `${path}.created_at`);
  asString(root.updated_at, `${path}.updated_at`);
  return root as unknown as TripSummary;
}

export function validateTripSummary(value: unknown, path = "trip"): TripSummary {
  return validateTripSummaryFields(value, path);
}

export function validateTripsPage(payload: unknown): TripsPage {
  const root = asRecord(payload, "trips");
  asNumber(root.count, "trips.count");
  asNullableString(root.next, "trips.next");
  asNullableString(root.previous, "trips.previous");
  asArray(root.results, "trips.results").forEach((item, index) => {
    validateTripSummaryFields(item, `trips.results[${index}]`);
  });
  return root as unknown as TripsPage;
}

function validateRiskSummary(value: unknown, path: string): RiskSummary {
  const root = asRecord(value, path);
  asRiskNumberRecord(root.risk_miles, `${path}.risk_miles`);
  asRiskNumberRecord(root.checkpoint_counts, `${path}.checkpoint_counts`);
  asNumber(root.total_checkpoints, `${path}.total_checkpoints`);
  asNumber(root.average_risk_score, `${path}.average_risk_score`);
  asRiskLevel(root.max_risk_level, `${path}.max_risk_level`);
  asNumber(root.max_risk_score, `${path}.max_risk_score`);
  asNumber(root.total_distance_miles, `${path}.total_distance_miles`);
  asNumber(root.duration_seconds, `${path}.duration_seconds`);
  asNumber(root.duration_minutes, `${path}.duration_minutes`);
  asString(root.eta, `${path}.eta`);
  asBoolean(root.weather_data_complete, `${path}.weather_data_complete`);
  asNumber(root.missing_weather_checkpoints, `${path}.missing_weather_checkpoints`);
  asNumber(root.load_rule_adjusted_checkpoints, `${path}.load_rule_adjusted_checkpoints`);
  asNumber(root.total_represented_miles, `${path}.total_represented_miles`);
  return root as unknown as RiskSummary;
}

function validateCheckpointWeather(value: unknown, path: string): CheckpointWeather {
  const root = asRecord(value, path);
  asString(root.status, `${path}.status`);
  asBoolean(root.available, `${path}.available`);
  asNullableString(root.forecast_time, `${path}.forecast_time`);
  asNullableNumber(root.wind_speed_mph, `${path}.wind_speed_mph`);
  asNullableNumber(root.rain_inches_per_hour, `${path}.rain_inches_per_hour`);
  asNullableNumber(root.snow_inches_per_hour, `${path}.snow_inches_per_hour`);
  asNullableNumber(root.weather_code, `${path}.weather_code`);
  return root as unknown as CheckpointWeather;
}

function validateCheckpointRisk(value: unknown, path: string): CheckpointRisk {
  const root = asRecord(value, path);
  asRiskLevel(root.risk_level, `${path}.risk_level`);
  asNumber(root.risk_score, `${path}.risk_score`);
  asRiskLevel(root.base_risk_level, `${path}.base_risk_level`);
  asNullableRisk(root.wind_risk, `${path}.wind_risk`);
  asNullableRisk(root.wind_risk_with_load, `${path}.wind_risk_with_load`);
  asNullableRisk(root.rain_risk, `${path}.rain_risk`);
  asNullableRisk(root.snow_risk, `${path}.snow_risk`);
  asNullableString(root.load_rule_applied, `${path}.load_rule_applied`);
  asStringArray(root.risk_basis, `${path}.risk_basis`);
  asStringArray(root.base_risk_basis, `${path}.base_risk_basis`);
  return root as unknown as CheckpointRisk;
}

function validateCheckpoint(value: unknown, path: string): Checkpoint {
  const root = asRecord(value, path);
  asNumber(root.sequence, `${path}.sequence`);
  asNumber(root.distance_from_origin_miles, `${path}.distance_from_origin_miles`);
  asNumber(root.segment_length_miles, `${path}.segment_length_miles`);
  asNumber(root.latitude, `${path}.latitude`);
  asNumber(root.longitude, `${path}.longitude`);
  asString(root.estimated_arrival_time, `${path}.estimated_arrival_time`);
  asBoolean(root.is_destination, `${path}.is_destination`);
  validateCheckpointWeather(root.weather, `${path}.weather`);
  validateCheckpointRisk(root.risk, `${path}.risk`);
  return root as unknown as Checkpoint;
}

function validateRouteGeometry(value: unknown, path: string): RouteGeometry {
  const root = asRecord(value, path);
  const type = asString(root.type, `${path}.type`);
  if (type !== "LineString") invalid(`${path}.type`, "LineString");
  asArray(root.coordinates, `${path}.coordinates`).forEach((coord, index) => {
    const pair = asArray(coord, `${path}.coordinates[${index}]`);
    if (pair.length < 2) invalid(`${path}.coordinates[${index}]`, "a [lon, lat] pair");
    asNumber(pair[0], `${path}.coordinates[${index}][0]`);
    asNumber(pair[1], `${path}.coordinates[${index}][1]`);
  });
  return root as unknown as RouteGeometry;
}

function validateRouteBounds(value: unknown, path: string): RouteBounds {
  const root = asRecord(value, path);
  asNumber(root.min_latitude, `${path}.min_latitude`);
  asNumber(root.min_longitude, `${path}.min_longitude`);
  asNumber(root.max_latitude, `${path}.max_latitude`);
  asNumber(root.max_longitude, `${path}.max_longitude`);
  return root as unknown as RouteBounds;
}

function validateRoute(value: unknown, path: string): Route {
  const root = asRecord(value, path);
  asString(root.id, `${path}.id`);
  asString(root.label, `${path}.label`);
  asNumber(root.alternative_index, `${path}.alternative_index`);
  asString(root.provider_route_id, `${path}.provider_route_id`);
  asNullableNumber(root.rank, `${path}.rank`);
  asBoolean(root.is_recommended, `${path}.is_recommended`);
  asBoolean(root.has_no_travel_conditions, `${path}.has_no_travel_conditions`);
  asNumber(root.distance_miles, `${path}.distance_miles`);
  asNumber(root.duration_seconds, `${path}.duration_seconds`);
  asNumber(root.duration_minutes, `${path}.duration_minutes`);
  asString(root.eta, `${path}.eta`);
  validateRouteBounds(root.bounds, `${path}.bounds`);
  validateRouteGeometry(root.geometry, `${path}.geometry`);
  asString(root.encoded_polyline, `${path}.encoded_polyline`);
  asRecord(root.provider_summary, `${path}.provider_summary`);
  validateRiskSummary(root.risk_summary, `${path}.risk_summary`);
  asArray(root.checkpoints, `${path}.checkpoints`).forEach((item, index) => {
    validateCheckpoint(item, `${path}.checkpoints[${index}]`);
  });
  return root as unknown as Route;
}

function validateRanking(value: unknown, path: string): RouteRanking {
  const root = asRecord(value, path);
  asString(root.route_id, `${path}.route_id`);
  asString(root.label, `${path}.label`);
  asNumber(root.alternative_index, `${path}.alternative_index`);
  asNumber(root.rank, `${path}.rank`);
  asBoolean(root.eligible, `${path}.eligible`);
  asString(root.priority_group, `${path}.priority_group`);
  asBoolean(root.is_recommended, `${path}.is_recommended`);
  return root as unknown as RouteRanking;
}

function validateComparison(value: unknown, path: string): RouteComparison {
  const root = asRecord(value, path);
  asString(root.route_id, `${path}.route_id`);
  asString(root.label, `${path}.label`);
  asNumber(root.rank, `${path}.rank`);
  asBoolean(root.eligible, `${path}.eligible`);
  asBoolean(root.has_no_travel_conditions, `${path}.has_no_travel_conditions`);
  asBoolean(root.is_recommended, `${path}.is_recommended`);
  const metrics = asRecord(root.metrics, `${path}.metrics`);
  const metricKeys: (keyof ComparisonMetrics)[] = [
    "severe_miles",
    "high_miles",
    "average_risk_score",
    "duration_minutes",
    "no_travel_miles",
  ];
  for (const key of metricKeys) asNumber(metrics[key], `${path}.metrics.${key}`);
  if (root.delta_vs_recommended !== null) {
    asNumberRecord(root.delta_vs_recommended, `${path}.delta_vs_recommended`);
  }
  asString(root.comparison_summary, `${path}.comparison_summary`);
  return root as unknown as RouteComparison;
}

function validateRecommendation(value: unknown, path: string): RecommendationPayload {
  const root = asRecord(value, path);
  asString(root.status, `${path}.status`);
  asBoolean(root.available, `${path}.available`);
  asNullableString(root.recommended_route_id, `${path}.recommended_route_id`);
  asNullableString(
    root.recommended_route_label,
    `${path}.recommended_route_label`,
  );
  asNullableString(root.decided_by, `${path}.decided_by`);
  asString(root.reason, `${path}.reason`);
  asStringArray(root.criteria, `${path}.criteria`);
  asStringArray(root.no_travel_route_ids, `${path}.no_travel_route_ids`);
  asBoolean(root.all_routes_have_no_travel, `${path}.all_routes_have_no_travel`);
  asArray(root.rankings, `${path}.rankings`).forEach((item, index) => {
    validateRanking(item, `${path}.rankings[${index}]`);
  });
  asArray(root.comparisons, `${path}.comparisons`).forEach((item, index) => {
    validateComparison(item, `${path}.comparisons[${index}]`);
  });
  return root as unknown as RecommendationPayload;
}

function validateAssumption(value: unknown, path: string): Assumption {
  const root = asRecord(value, path);
  asString(root.id, `${path}.id`);
  asString(root.title, `${path}.title`);
  asString(root.decision, `${path}.decision`);
  return root as unknown as Assumption;
}

function validateAnalysisMetadata(value: unknown, path: string): AnalysisMetadata {
  const root = asRecord(value, path);
  if (root.methodology_version !== undefined) {
    asString(root.methodology_version, `${path}.methodology_version`);
  }
  if (root.alternatives_requested !== undefined) {
    asNumber(root.alternatives_requested, `${path}.alternatives_requested`);
  }
  if (root.alternatives_returned !== undefined) {
    asNumber(root.alternatives_returned, `${path}.alternatives_returned`);
  }
  if (root.provider_limitations !== undefined) {
    asStringArray(root.provider_limitations, `${path}.provider_limitations`);
  }
  if (root.checkpoint_counts_by_route !== undefined) {
    asNumberRecord(root.checkpoint_counts_by_route, `${path}.checkpoint_counts_by_route`);
  }
  if (root.total_checkpoints !== undefined) {
    asNumber(root.total_checkpoints, `${path}.total_checkpoints`);
  }
  if (root.weather !== undefined) {
    const weather = asRecord(root.weather, `${path}.weather`);
    asString(weather.provider, `${path}.weather.provider`);
    asNumber(weather.forecast_horizon_days, `${path}.weather.forecast_horizon_days`);
    asNumber(
      weather.checkpoints_with_missing_weather,
      `${path}.weather.checkpoints_with_missing_weather`,
    );
    asNumber(
      weather.load_rule_adjusted_checkpoints,
      `${path}.weather.load_rule_adjusted_checkpoints`,
    );
  }
  if (root.heatmap !== undefined) {
    const heatmap = asRecord(root.heatmap, `${path}.heatmap`);
    if (heatmap.status !== undefined) asString(heatmap.status, `${path}.heatmap.status`);
    if (heatmap.cell_count !== undefined) {
      asNumber(heatmap.cell_count, `${path}.heatmap.cell_count`);
    }
    if (heatmap.built_during !== undefined) {
      asString(heatmap.built_during, `${path}.heatmap.built_during`);
    }
    if (heatmap.forecast_horizon_hours !== undefined) {
      asNumber(heatmap.forecast_horizon_hours, `${path}.heatmap.forecast_horizon_hours`);
    }
    if (heatmap.error_code !== undefined) {
      asString(heatmap.error_code, `${path}.heatmap.error_code`);
    }
    if (heatmap.message !== undefined) {
      asString(heatmap.message, `${path}.heatmap.message`);
    }
  }
  return root as unknown as AnalysisMetadata;
}

export function validateTripDetail(payload: unknown): TripDetail {
  const root = asRecord(payload, "trip");
  validateTripSummaryFields(root, "trip");
  asArray(root.routes, "trip.routes").forEach((item, index) => {
    validateRoute(item, `trip.routes[${index}]`);
  });
  validateRecommendation(root.recommendation, "trip.recommendation");
  const providers = asRecord(root.providers, "trip.providers");
  if (providers.routing !== undefined && providers.routing !== null) {
    asString(providers.routing, "trip.providers.routing");
  }
  if (providers.routing_profile !== undefined && providers.routing_profile !== null) {
    asString(providers.routing_profile, "trip.providers.routing_profile");
  }
  if (providers.geocoding !== undefined) {
    asString(providers.geocoding, "trip.providers.geocoding");
  }
  if (providers.weather !== undefined) {
    asString(providers.weather, "trip.providers.weather");
  }
  validateAnalysisMetadata(root.analysis_metadata, "trip.analysis_metadata");
  asArray(root.assumptions, "trip.assumptions").forEach((item, index) => {
    validateAssumption(item, `trip.assumptions[${index}]`);
  });
  asString(root.methodology_version, "trip.methodology_version");
  return root as unknown as TripDetail;
}

function validateHeatmapWeather(value: unknown, path: string): void {
  const root = asRecord(value, path);
  asNumber(root.wind_speed_mph, `${path}.wind_speed_mph`);
  asNumber(root.rain_inches_per_hour, `${path}.rain_inches_per_hour`);
  asNumber(root.snow_inches_per_hour, `${path}.snow_inches_per_hour`);
  asNullableNumber(root.weather_code, `${path}.weather_code`);
}

function validateHeatmapRisk(value: unknown, path: string): HeatmapRisk {
  const root = asRecord(value, path);
  asRiskLevel(root.risk_level, `${path}.risk_level`);
  asNumber(root.risk_score, `${path}.risk_score`);
  asRiskLevel(root.base_risk_level, `${path}.base_risk_level`);
  asNullableRisk(root.wind_risk, `${path}.wind_risk`);
  asNullableRisk(root.wind_risk_with_load, `${path}.wind_risk_with_load`);
  asNullableRisk(root.rain_risk, `${path}.rain_risk`);
  asNullableRisk(root.snow_risk, `${path}.snow_risk`);
  asNullableString(root.load_rule_applied, `${path}.load_rule_applied`);
  asStringArray(root.risk_basis, `${path}.risk_basis`);
  return root as unknown as HeatmapRisk;
}

function validateHeatmapHour(value: unknown, path: string): HeatmapHour {
  const root = asRecord(value, path);
  asNumber(root.hour_offset, `${path}.hour_offset`);
  asNullableString(root.forecast_time, `${path}.forecast_time`);
  asString(root.weather_status, `${path}.weather_status`);
  if (root.weather !== null) {
    validateHeatmapWeather(root.weather, `${path}.weather`);
  }
  validateHeatmapRisk(root.risk, `${path}.risk`);
  return root as unknown as HeatmapHour;
}

function validateHeatmapCell(value: unknown, path: string): HeatmapCell {
  const root = asRecord(value, path);
  asString(root.cell_id, `${path}.cell_id`);
  asString(root.cell_key, `${path}.cell_key`);
  asNumber(root.latitude, `${path}.latitude`);
  asNumber(root.longitude, `${path}.longitude`);
  asArray(root.hours, `${path}.hours`).forEach((item, index) => {
    validateHeatmapHour(item, `${path}.hours[${index}]`);
  });
  return root as unknown as HeatmapCell;
}

export function validateHeatmapResponse(payload: unknown): HeatmapResponse {
  const root = asRecord(payload, "heatmap");
  asString(root.trip_id, "heatmap.trip_id");
  asString(root.base_time, "heatmap.base_time");
  asNumber(root.forecast_horizon_hours, "heatmap.forecast_horizon_hours");
  asArray(root.hour_offsets, "heatmap.hour_offsets").forEach((item, index) => {
    asNumber(item, `heatmap.hour_offsets[${index}]`);
  });
  asNumber(root.load_weight_lbs, "heatmap.load_weight_lbs");
  asNumber(root.cell_count, "heatmap.cell_count");
  asArray(root.risk_legend, "heatmap.risk_legend").forEach((item, index) => {
    const legend = asRecord(item, `heatmap.risk_legend[${index}]`);
    asRiskLevel(legend.risk_level, `heatmap.risk_legend[${index}].risk_level`);
    asNumber(legend.score, `heatmap.risk_legend[${index}].score`);
  });
  if (root.selection !== null) invalid("heatmap.selection", "null for a full heatmap");
  asArray(root.cells, "heatmap.cells").forEach((item, index) => {
    validateHeatmapCell(item, `heatmap.cells[${index}]`);
  });
  return root as unknown as HeatmapResponse;
}
