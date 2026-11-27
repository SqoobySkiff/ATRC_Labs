from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, Field

from app.schemas.common import LengthMeasurementOut, TimestampOut

class BookingCreateRequest(BaseModel):

    cell_id: UUID
    item_id: UUID
    start_time: datetime
    end_time: datetime

class BookingOut(BaseModel):

    id: UUID
    cell_id: UUID
    cell_code: str | None
    item_id: UUID
    item_name: str | None
    booked_by_label: str
    start_time: TimestampOut
    end_time: TimestampOut
    status: str
    created_at: TimestampOut

class PlacementConfirmRequest(BaseModel):

    booking_id: UUID
    event_type: str = Field(
        default="PLACEMENT_CONFIRMED",
        pattern="^(QR_SCANNED|PLACEMENT_CONFIRMED|REMOVAL_CONFIRMED)$",
    )
    source_channel: str = Field(default="ANDROID_QR", pattern="^(ANDROID_QR|WEB_CONSOLE)$")

class PlacementEventOut(BaseModel):

    id: UUID
    booking_id: UUID
    cell_id: UUID
    event_type: str
    source_channel: str
    measured_distance: LengthMeasurementOut | None
    sensor_verified: bool
    booking_status: str
    cell_logical_status: str
    created_at: TimestampOut
