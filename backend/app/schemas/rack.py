from uuid import UUID
from pydantic import BaseModel, Field

from app.core.constants import (
    DEFAULT_BASELINE_MM,
    DEFAULT_DEBOUNCE_MS,
    DEFAULT_HYSTERESIS_MM,
    DEFAULT_THRESHOLD_DELTA_MM,
    MAX_CELL_BASELINE_MM,
    MAX_DEBOUNCE_MS,
    MIN_CELL_BASELINE_MM,
    PROFILED_HEIGHT_TOLERANCE_MM,
)
from app.schemas.common import LengthMeasurementOut, TimestampOut

class RackCreateRequest(BaseModel):

    code: str = Field(min_length=2, max_length=64, pattern="^[a-zA-Z0-9_-]+$")
    name: str = Field(min_length=2, max_length=200)
    location: str = Field(min_length=2, max_length=255)
    rows_count: int = Field(ge=1, le=12)
    cols_count: int = Field(ge=1, le=12)
    ble_mac_address: str = Field(min_length=11, max_length=32)
    default_baseline_mm: int = Field(
        default=DEFAULT_BASELINE_MM,
        ge=MIN_CELL_BASELINE_MM,
        le=MAX_CELL_BASELINE_MM,
    )
    firmware_version: str = Field(default="1.2.0", min_length=1, max_length=32)

class RackUpdateRequest(BaseModel):

    name: str | None = Field(default=None, min_length=2, max_length=200)
    location: str | None = Field(default=None, min_length=2, max_length=255)
    firmware_version: str | None = Field(default=None, min_length=1, max_length=32)
    status: str | None = Field(default=None, min_length=2, max_length=32)

class RackOut(BaseModel):

    id: UUID
    code: str
    name: str
    location: str
    rows_count: int
    cols_count: int
    ble_mac_address: str
    firmware_version: str
    status: str
    last_seen_at: TimestampOut | None
    created_at: TimestampOut

class RackWithTokenOut(RackOut):

    device_token: str

class CellUpdateRequest(BaseModel):

    max_height_mm: int | None = Field(default=None, ge=MIN_CELL_BASELINE_MM, le=MAX_CELL_BASELINE_MM)
    logical_status: str | None = None

class CalibrationRequest(BaseModel):

    baseline_mm: int = Field(ge=MIN_CELL_BASELINE_MM, le=MAX_CELL_BASELINE_MM)
    threshold_delta_mm: int = Field(default=DEFAULT_THRESHOLD_DELTA_MM, ge=10, le=200)
    hysteresis_mm: int = Field(default=DEFAULT_HYSTERESIS_MM, ge=2, le=50)
    debounce_ms: int = Field(default=DEFAULT_DEBOUNCE_MS, ge=500, le=MAX_DEBOUNCE_MS)
    sample_sigma_mm: float | None = Field(default=None, ge=0.0, le=50.0)
    source: str = Field(default="ANDROID_BLE", pattern="^(ANDROID_BLE|WEB_ADMIN)$")

class CalibrationLogOut(BaseModel):

    id: UUID
    cell_id: UUID
    prev_baseline_mm: LengthMeasurementOut
    new_baseline_mm: LengthMeasurementOut
    threshold_delta_mm: LengthMeasurementOut
    hysteresis_mm: LengthMeasurementOut
    debounce_ms: int
    sample_sigma_mm: float | None
    source: str
    calibrated_at: TimestampOut

class CellOut(BaseModel):

    id: UUID
    rack_id: UUID
    rack_code: str
    cell_code: str
    sensor_code: str
    row_index: int
    col_index: int
    qr_token: str
    qr_uri: str
    max_height: LengthMeasurementOut
    baseline: LengthMeasurementOut
    threshold_delta: LengthMeasurementOut
    hysteresis: LengthMeasurementOut
    debounce_ms: int
    last_distance: LengthMeasurementOut | None
    estimated_object_height: LengthMeasurementOut | None
    physical_state: str
    logical_status: str
    fsm_state: str
    ui_color: str
    updated_at: TimestampOut

class CellQrLookupOut(BaseModel):

    cell: CellOut
    active_booking_id: UUID | None
    active_booking_status: str | None
    expected_item_name: str | None
    expected_item_height: LengthMeasurementOut | None

class RackSchemeOut(BaseModel):

    rack: RackOut
    cells: list[CellOut]

class RackLayoutCellUpdate(BaseModel):

    cell_id: UUID
    row_index: int = Field(ge=1, le=12)
    col_index: int = Field(ge=1, le=12)
    sensor_code: str = Field(min_length=1, max_length=16)
    cell_code: str | None = Field(default=None, min_length=1, max_length=16)

class RackLayoutUpdateRequest(BaseModel):

    rows_count: int = Field(ge=1, le=12)
    cols_count: int = Field(ge=1, le=12)
    transfer_sensor_calibration: bool = True
    cells: list[RackLayoutCellUpdate]

class RemoteCalibrationRequest(BaseModel):

    only_empty: bool = True
    cell_ids: list[UUID] | None = None

class RemoteCalibrationCellOut(BaseModel):

    cell_id: str
    cell_code: str
    sensor_code: str
    status: str
    prev_baseline_mm: int
    new_baseline_mm: int | None = None
    sample_sigma_mm: float | None = None
    error: str | None = None
    finished_at_utc: str | None = None

class RemoteCalibrationJobOut(BaseModel):

    job_id: str
    rack_id: str
    rack_code: str
    status: str
    total_cells: int
    completed_cells: int
    failed_cells: int
    progress_pct: int
    created_at_utc: str
    updated_at_utc: str
    cells: list[RemoteCalibrationCellOut]

class ItemCreateRequest(BaseModel):

    sku: str = Field(min_length=2, max_length=64)
    name_uk: str = Field(min_length=2, max_length=200)
    name_en: str = Field(min_length=2, max_length=200)
    category: str = Field(min_length=2, max_length=100)
    expected_height_mm: int = Field(ge=10, le=1800)
    height_tolerance_mm: int = Field(default=PROFILED_HEIGHT_TOLERANCE_MM, ge=5, le=150)
    description: str | None = None

class ItemUpdateRequest(BaseModel):

    name_uk: str | None = Field(default=None, min_length=2, max_length=200)
    name_en: str | None = Field(default=None, min_length=2, max_length=200)
    category: str | None = Field(default=None, min_length=2, max_length=100)
    expected_height_mm: int | None = Field(default=None, ge=10, le=1800)
    height_tolerance_mm: int | None = Field(default=None, ge=5, le=150)
    description: str | None = None
    is_active: bool | None = None

class ItemOut(BaseModel):

    id: UUID
    sku: str
    name: str
    name_uk: str
    name_en: str
    category: str
    expected_height: LengthMeasurementOut
    height_tolerance: LengthMeasurementOut
    description: str | None
    is_active: bool
    created_at: TimestampOut
