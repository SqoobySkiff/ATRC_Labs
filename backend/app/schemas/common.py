from dataclasses import dataclass
from datetime import datetime
from pydantic import BaseModel

from app.core.i18n import LocalizationService

@dataclass(frozen=True)
class RequestContext:

    locale: str
    unit_system: str
    timezone: str

class LengthMeasurementOut(BaseModel):

    mm: int
    display_value: float
    display_unit: str

class TimestampOut(BaseModel):

    utc: str
    local: str
    timezone: str
    text_direction: str

class LocalizedMessageOut(BaseModel):

    message: str
    locale: str

def build_length_out(value_mm: int | None, ctx: RequestContext) -> LengthMeasurementOut | None:
    formatted = LocalizationService.format_length(value_mm, ctx.unit_system, ctx.locale)
    return LengthMeasurementOut(**formatted) if formatted is not None else None

def build_timestamp_out(dt: datetime | None, ctx: RequestContext) -> TimestampOut | None:
    formatted = LocalizationService.format_timestamp(dt, ctx.locale, ctx.timezone)
    return TimestampOut(**formatted) if formatted is not None else None
