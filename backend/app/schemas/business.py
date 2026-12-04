from datetime import date, datetime
from uuid import UUID
from pydantic import BaseModel, Field

from app.schemas.common import LengthMeasurementOut, TimestampOut
from app.schemas.telemetry import DiscrepancyOut, UsageAggregateOut

class DiscrepancyEvaluateRequest(BaseModel):

    rack_id: UUID | None = None
    reference_time: datetime | None = None

class DiscrepancyEvaluateResponse(BaseModel):

    evaluated_cells: int
    created_count: int
    updated_count: int
    created: list[DiscrepancyOut]
    updated: list[DiscrepancyOut]

class DiscrepancyResolveRequest(BaseModel):

    status: str = Field(default="RESOLVED", pattern="^(RESOLVED|IGNORED)$")
    apply_suggested_fix: bool = False
    resolution_note: str | None = Field(default=None, max_length=500)

class DiscrepancyResolveResponse(BaseModel):

    discrepancy: DiscrepancyOut
    applied_action: str | None
    message: str

class DiscrepancyDiagnoseResponse(BaseModel):

    discrepancy: DiscrepancyOut
    provider: str

class AnalyticsRecomputeRequest(BaseModel):

    period_date: date
    rack_id: UUID | None = None
    include_hourly: bool = True

class AnalyticsRecomputeResponse(BaseModel):

    period_date: date
    computed_count: int
    aggregates: list[UsageAggregateOut]

class CellSignalHealthOut(BaseModel):

    cell_id: UUID
    cell_code: str
    samples_count: int
    mean_distance: LengthMeasurementOut | None
    std_dev_mm: float
    baseline_drift_mm: float
    mean_signal_quality: float | None
    health_status: str

class RackAnalyticsSummaryOut(BaseModel):

    rack_id: UUID
    rack_code: str
    lookback_days: int
    total_cells: int
    occupied_cells: int
    free_cells: int
    reserved_cells: int
    anomaly_cells: int
    avg_occupancy_rate_pct: float
    avg_idle_booking_ratio_pct: float
    avg_space_utilization_pct: float
    total_turnover_count: int
    open_discrepancies_total: int
    discrepancies_by_rule: dict[str, int]
    discrepancies_by_severity: dict[str, int]
    sensor_health: list[CellSignalHealthOut]
