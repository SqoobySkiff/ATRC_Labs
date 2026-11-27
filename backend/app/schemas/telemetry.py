from datetime import date, datetime
from uuid import UUID
from pydantic import BaseModel, Field

from app.schemas.common import LengthMeasurementOut, TimestampOut

class TelemetryStreamRequest(BaseModel):

    rack_id: str = Field(min_length=2, max_length=64)
    cell_code: str = Field(min_length=1, max_length=16)
    distance_mm: int = Field(ge=0, le=4000)
    is_present: bool
    sigma_mm: float | None = Field(default=None, ge=0.0, le=500.0)
    signal_quality: float | None = Field(default=None, ge=0.0, le=1.0)
    recorded_at: datetime | None = None

class TelemetryStreamResponse(BaseModel):

    reading_id: UUID
    cell_id: UUID
    cell_code: str
    physical_state: str
    transition_recorded: bool
    estimated_height: LengthMeasurementOut

class BatchReadingItem(BaseModel):

    cell_code: str = Field(min_length=1, max_length=16)
    timestamp: datetime
    distance_mm: int = Field(ge=0, le=4000)
    baseline_mm: int = Field(ge=1, le=4000)
    is_present: bool
    signal_quality: float | None = Field(default=None, ge=0.0, le=1.0)

class BatchTransitionItem(BaseModel):

    cell_code: str = Field(min_length=1, max_length=16)
    occurred_at: datetime
    from_state: str = Field(pattern="^(EMPTY|OCCUPIED|CALIBRATING|SENSOR_ERROR)$")
    to_state: str = Field(pattern="^(EMPTY|OCCUPIED|CALIBRATING|SENSOR_ERROR)$")
    prev_distance_mm: int = Field(ge=0, le=4000)
    new_distance_mm: int = Field(ge=0, le=4000)
    stabilization_ms: int = Field(default=0, ge=0)

class TelemetryBatchRequest(BaseModel):

    rack_id: str = Field(min_length=2, max_length=64)
    firmware_version: str = Field(default="1.2.0", min_length=1, max_length=32)
    sent_at: datetime
    readings: list[BatchReadingItem] = Field(default_factory=list, max_length=1000)
    transitions: list[BatchTransitionItem] = Field(default_factory=list, max_length=1000)

class TelemetryBatchResponse(BaseModel):

    rack_code: str
    inserted_readings: int
    deduplicated_readings: int
    inserted_transitions: int
    deduplicated_transitions: int

class StateTransitionOut(BaseModel):

    id: UUID
    cell_id: UUID
    matched_booking_id: UUID | None
    from_state: str
    to_state: str
    prev_distance: LengthMeasurementOut
    new_distance: LengthMeasurementOut
    derived_height: LengthMeasurementOut
    stabilization_ms: int
    occurred_at: TimestampOut

class UsageAggregateOut(BaseModel):

    id: UUID
    cell_id: UUID
    period_date: date
    period_hour: int | None
    occupancy_rate_pct: float
    idle_booking_ratio_pct: float
    space_utilization_pct: float
    turnover_count: int
    avg_duration_sec: int
    discrepancy_count: int

class DiscrepancyOut(BaseModel):

    id: UUID
    cell_id: UUID
    booking_id: UUID | None
    rule_code: str
    severity: str
    status: str
    context_snapshot: dict | None
    llm_root_cause: str | None
    llm_confidence: float | None
    llm_explanation_uk: str | None
    llm_recommendation_uk: str | None
    llm_suggested_fix: dict | None
    detected_at: TimestampOut
    resolved_at: TimestampOut | None

class SystemSettingUpdateRequest(BaseModel):

    value_json: dict
    category: str | None = Field(default=None, min_length=2, max_length=64)
    description_uk: str | None = None

class SystemSettingOut(BaseModel):

    key: str
    value_json: dict
    category: str
    description_uk: str
    updated_at: TimestampOut
