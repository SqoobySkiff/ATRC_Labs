from uuid import UUID
from pydantic import BaseModel, EmailStr, Field

from app.schemas.common import TimestampOut

class UserRegisterRequest(BaseModel):

    email: EmailStr
    full_name: str = Field(min_length=2, max_length=200)
    password: str = Field(min_length=8, max_length=128)
    preferred_locale: str = Field(default="uk", pattern="^(uk|en)$")
    unit_system: str = Field(default="metric", pattern="^(metric|imperial)$")
    timezone: str = Field(default="Europe/Kyiv", min_length=2, max_length=64)
    gdpr_consent: bool = Field(default=True)

class UserLoginRequest(BaseModel):

    email: EmailStr
    password: str = Field(min_length=1, max_length=128)

class TokenResponse(BaseModel):

    access_token: str
    token_type: str = "bearer"
    role: str
    public_label: str

class UserUpdateRequest(BaseModel):

    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    role: str | None = Field(default=None, pattern="^(ADMIN|LAB_MANAGER|TECHNICIAN|MEMBER)$")
    preferred_locale: str | None = Field(default=None, pattern="^(uk|en)$")
    unit_system: str | None = Field(default=None, pattern="^(metric|imperial)$")
    timezone: str | None = Field(default=None, min_length=2, max_length=64)
    is_active: bool | None = None

class UserOut(BaseModel):

    id: UUID
    email: str
    full_name: str
    public_label: str
    role: str
    preferred_locale: str
    unit_system: str
    timezone: str
    is_active: bool
    is_anonymized: bool
    created_at: TimestampOut

class GdprExportOut(BaseModel):

    profile: UserOut
    bookings_count: int
    bookings: list[dict]
    exported_at: TimestampOut
