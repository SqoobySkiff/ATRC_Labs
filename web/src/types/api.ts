export type Locale = "uk" | "en";
export type UnitSystem = "metric" | "imperial";
export type ThemeMode = "dark" | "light";
export type UserRole = "ADMIN" | "LAB_MANAGER" | "TECHNICIAN" | "MEMBER";
export type UiColor = "GREEN" | "BLUE" | "PURPLE" | "YELLOW" | "RED" | "GRAY";

export interface LengthMeasurementOut {
  mm: number;
  display_value: number;
  display_unit: string;
}

export interface TimestampOut {
  utc: string;
  local: string;
  timezone: string;
  text_direction: string;
}

export interface LocalizedMessageOut {
  message: string;
  locale: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  role: UserRole;
  public_label: string;
}

export interface UserOut {
  id: string;
  email: string;
  full_name: string;
  public_label: string;
  role: UserRole;
  preferred_locale: Locale;
  unit_system: UnitSystem;
  timezone: string;
  is_active: boolean;
  is_anonymized: boolean;
  created_at: TimestampOut;
}

export interface GdprExportOut {
  profile: UserOut;
  bookings_count: number;
  bookings: Array<Record<string, unknown>>;
  exported_at: TimestampOut;
}

export interface RackOut {
  id: string;
  code: string;
  name: string;
  location: string;
  rows_count: number;
  cols_count: number;
  ble_mac_address: string;
  firmware_version: string;
  status: string;
  last_seen_at: TimestampOut | None | null;
  created_at: TimestampOut;
}

type None = never;

export interface RackWithTokenOut extends RackOut {
  device_token: string;
}

export interface CellOut {
  id: string;
  rack_id: string;
  rack_code: string;
  cell_code: string;
  sensor_code: string;
  row_index: number;
  col_index: number;
  qr_token: string;
  qr_uri: string;
  max_height: LengthMeasurementOut;
  baseline: LengthMeasurementOut;
  threshold_delta: LengthMeasurementOut;
  hysteresis: LengthMeasurementOut;
  debounce_ms: number;
  last_distance: LengthMeasurementOut | null;
  estimated_object_height: LengthMeasurementOut | null;
  physical_state: string;
  logical_status: string;
  fsm_state: string;
  ui_color: UiColor;
  updated_at: TimestampOut;
}

export interface RackSchemeOut {
  rack: RackOut;
  cells: CellOut[];
}

export interface RackLayoutCellUpdate {
  cell_id: string;
  row_index: number;
  col_index: number;
  sensor_code: string;
  cell_code?: string;
}

export interface RackLayoutUpdateRequest {
  rows_count: number;
  cols_count: number;
  transfer_sensor_calibration: boolean;
  cells: RackLayoutCellUpdate[];
}

export interface RemoteCalibrationCellOut {
  cell_id: string;
  cell_code: string;
  sensor_code: string;
  status: string;
  prev_baseline_mm: number;
  new_baseline_mm: number | null;
  sample_sigma_mm: number | null;
  error: string | null;
  finished_at_utc: string | null;
}

export interface RemoteCalibrationJobOut {
  job_id: string;
  rack_id: string;
  rack_code: string;
  status: string;
  total_cells: number;
  completed_cells: number;
  failed_cells: number;
  progress_pct: number;
  created_at_utc: string;
  updated_at_utc: string;
  cells: RemoteCalibrationCellOut[];
}

export interface CellQrLookupOut {
  cell: CellOut;
  active_booking_id: string | null;
  active_booking_status: string | null;
  expected_item_name: string | null;
  expected_item_height: LengthMeasurementOut | null;
}

export interface CalibrationLogOut {
  id: string;
  cell_id: string;
  prev_baseline_mm: LengthMeasurementOut;
  new_baseline_mm: LengthMeasurementOut;
  threshold_delta_mm: LengthMeasurementOut;
  hysteresis_mm: LengthMeasurementOut;
  debounce_ms: number;
  sample_sigma_mm: number | null;
  source: string;
  calibrated_at: TimestampOut;
}

export interface ItemOut {
  id: string;
  sku: string;
  name: string;
  name_uk: string;
  name_en: string;
  category: string;
  expected_height: LengthMeasurementOut;
  height_tolerance: LengthMeasurementOut;
  description: string | null;
  is_active: boolean;
  created_at: TimestampOut;
}

export interface BookingOut {
  id: string;
  cell_id: string;
  cell_code: string | null;
  item_id: string;
  item_name: string | null;
  booked_by_label: string;
  start_time: TimestampOut;
  end_time: TimestampOut;
  status: string;
  created_at: TimestampOut;
}

export interface PlacementEventOut {
  id: string;
  booking_id: string;
  cell_id: string;
  event_type: string;
  source_channel: string;
  measured_distance: LengthMeasurementOut | null;
  sensor_verified: boolean;
  booking_status: string;
  cell_logical_status: string;
  created_at: TimestampOut;
}

export interface StateTransitionOut {
  id: string;
  cell_id: string;
  matched_booking_id: string | null;
  from_state: string;
  to_state: string;
  prev_distance: LengthMeasurementOut;
  new_distance: LengthMeasurementOut;
  derived_height: LengthMeasurementOut;
  stabilization_ms: number;
  occurred_at: TimestampOut;
}

export interface UsageAggregateOut {
  id: string;
  cell_id: string;
  period_date: string;
  period_hour: number | null;
  occupancy_rate_pct: number;
  idle_booking_ratio_pct: number;
  space_utilization_pct: number;
  turnover_count: number;
  avg_duration_sec: number;
  discrepancy_count: number;
}

export interface DiscrepancyOut {
  id: string;
  cell_id: string;
  booking_id: string | null;
  rule_code: string;
  severity: string;
  status: string;
  context_snapshot: Record<string, unknown> | null;
  llm_root_cause: string | null;
  llm_confidence: number | null;
  llm_explanation_uk: string | null;
  llm_recommendation_uk: string | null;
  llm_suggested_fix: Record<string, unknown> | null;
  detected_at: TimestampOut;
  resolved_at: TimestampOut | null;
}

export interface DiscrepancyEvaluateResponse {
  evaluated_cells: number;
  created_count: number;
  updated_count: number;
  created: DiscrepancyOut[];
  updated: DiscrepancyOut[];
}

export interface DiscrepancyDiagnoseResponse {
  discrepancy: DiscrepancyOut;
  provider: string;
}

export interface DiscrepancyResolveResponse {
  discrepancy: DiscrepancyOut;
  applied_action: string | null;
  message: string;
}

export interface AnalyticsRecomputeResponse {
  period_date: string;
  computed_count: number;
  aggregates: UsageAggregateOut[];
}

export interface CellSignalHealthOut {
  cell_id: string;
  cell_code: string;
  samples_count: number;
  mean_distance: LengthMeasurementOut | null;
  std_dev_mm: number;
  baseline_drift_mm: number;
  mean_signal_quality: number | null;
  health_status: string;
}

export interface RackAnalyticsSummaryOut {
  rack_id: string;
  rack_code: string;
  lookback_days: number;
  total_cells: number;
  occupied_cells: number;
  free_cells: number;
  reserved_cells: number;
  anomaly_cells: number;
  avg_occupancy_rate_pct: number;
  avg_idle_booking_ratio_pct: number;
  avg_space_utilization_pct: number;
  total_turnover_count: number;
  open_discrepancies_total: number;
  discrepancies_by_rule: Record<string, number>;
  discrepancies_by_severity: Record<string, number>;
  sensor_health: CellSignalHealthOut[];
}

export interface SystemSettingOut {
  key: string;
  value_json: Record<string, unknown>;
  category: string;
  description_uk: string;
  updated_at: TimestampOut;
}

export interface AuditLogOut {
  id: string;
  actor_user_id: string | null;
  action_type: string;
  target_entity: string;
  details_json: Record<string, unknown> | null;
  created_at: TimestampOut;
}

export interface SystemHealthOverviewOut {
  status: string;
  checked_at: TimestampOut;
  table_row_counts: Record<string, number>;
  racks_total: number;
  racks_online: number;
  open_discrepancies: number;
  active_ws_connections: number;
  active_certificates: number;
  expiring_soon_certificates: number;
}

export interface RetentionPurgeResponse {
  dry_run: boolean;
  telemetry_retention_days: number;
  archive_retention_days: number;
  telemetry_readings_affected: number;
  state_transitions_affected: number;
  placement_events_affected: number;
  executed_at: TimestampOut;
  message: string;
}

export interface BackupMetadataOut {
  backup_id: string;
  filename: string;
  size_bytes: number;
  sha256_checksum: string;
  created_at: TimestampOut;
  settings_count: number;
  items_count: number;
  racks_count: number;
}

export interface SystemExportOut {
  schema_version: string;
  exported_at_utc: string;
  sha256_checksum: string;
  data: Record<string, unknown>;
}

export interface SystemImportResponse {
  dry_run: boolean;
  sha256_checksum: string;
  settings_upserted: number;
  items_created: number;
  items_updated: number;
  racks_updated: number;
  message: string;
}

export interface CertificateOut {
  id: string;
  common_name: string;
  cert_type: string;
  rack_id: string | null;
  serial_number: string;
  fingerprint_sha256: string;
  issuer_cn: string;
  certificate_pem: string;
  not_before: TimestampOut;
  not_after: TimestampOut;
  status: string;
  effective_status: string;
  days_remaining: number;
  revoked_at: TimestampOut | null;
  created_at: TimestampOut;
}

export interface CertificateIssuedOut extends CertificateOut {
  private_key_pem: string;
}

export interface WsRackEvent {
  event:
    | "CELL_DISTANCE_UPDATED"
    | "TRANSITION_OCCURRED"
    | "CELL_CALIBRATED"
    | "DISCREPANCY_DETECTED"
    | "RACK_LAYOUT_UPDATED"
    | "CALIBRATION_JOB_UPDATED"
    | string;
  rack_code?: string;
  cell_code?: string;
  sensor_code?: string;
  job?: RemoteCalibrationJobOut;
  distance_mm?: number;
  estimated_height_mm?: number;
  estimated_object_height_mm?: number;
  physical_state?: string;
  logical_status?: string;
  fsm_state?: string;
  ui_color?: UiColor;
  recorded_at?: string;
  from_state?: string;
  to_state?: string;
  derived_height_mm?: number;
  occurred_at?: string;
  prev_baseline_mm?: number;
  new_baseline_mm?: number;
  sample_sigma_mm?: number;
  source?: string;
  calibrated_at?: string;
  discrepancy_id?: string;
  rule_code?: string;
  severity?: string;
  llm_root_cause?: string;
  llm_explanation_uk?: string;
}
