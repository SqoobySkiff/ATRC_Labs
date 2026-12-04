from typing import Any
from uuid import UUID
from pydantic import BaseModel, EmailStr, Field

from app.schemas.common import TimestampOut

class AdminUserCreateRequest(BaseModel):

    email: EmailStr
    full_name: str = Field(min_length=2, max_length=200)
    password: str = Field(min_length=8, max_length=128)
    role: str = Field(pattern="^(ADMIN|LAB_MANAGER|TECHNICIAN|MEMBER)$")
    preferred_locale: str = Field(default="uk", pattern="^(uk|en)$")
    unit_system: str = Field(default="metric", pattern="^(metric|imperial)$")
    timezone: str = Field(default="Europe/Kyiv", min_length=2, max_length=64)

class AdminUserStatusRequest(BaseModel):

    is_active: bool

class AdminResetPasswordRequest(BaseModel):

    new_password: str = Field(min_length=8, max_length=128)

class AuditLogOut(BaseModel):

    id: UUID
    actor_user_id: UUID | None
    action_type: str
    target_entity: str
    details_json: dict | None
    created_at: TimestampOut

class SystemHealthOverviewOut(BaseModel):

    status: str
    checked_at: TimestampOut
    table_row_counts: dict[str, int]
    racks_total: int
    racks_online: int
    open_discrepancies: int
    active_ws_connections: int
    active_certificates: int
    expiring_soon_certificates: int

class RetentionPurgeRequest(BaseModel):

    dry_run: bool = True
    telemetry_retention_days: int | None = Field(default=None, ge=1, le=3650)
    archive_retention_days: int | None = Field(default=None, ge=30, le=3650)
    include_archives: bool = False

class RetentionPurgeResponse(BaseModel):

    dry_run: bool
    telemetry_retention_days: int
    archive_retention_days: int
    telemetry_readings_affected: int
    state_transitions_affected: int
    placement_events_affected: int
    executed_at: TimestampOut
    message: str

class BackupMetadataOut(BaseModel):

    backup_id: str
    filename: str
    size_bytes: int
    sha256_checksum: str
    created_at: TimestampOut
    settings_count: int
    items_count: int
    racks_count: int

class SystemExportOut(BaseModel):

    schema_version: str
    exported_at_utc: str
    sha256_checksum: str
    data: dict[str, Any]

class SystemImportRequest(BaseModel):

    sha256_checksum: str | None = None
    dry_run: bool = False
    data: dict[str, Any]

class SystemImportResponse(BaseModel):

    dry_run: bool
    sha256_checksum: str
    settings_upserted: int
    items_created: int
    items_updated: int
    racks_updated: int
    message: str

class CertificateIssueRequest(BaseModel):

    common_name: str = Field(min_length=2, max_length=200)
    cert_type: str = Field(default="IOT_DEVICE", pattern="^(SERVER_TLS|IOT_DEVICE)$")
    validity_days: int = Field(default=365, ge=1, le=3650)
    rack_id: UUID | None = None

class CertificateRotateRequest(BaseModel):

    validity_days: int = Field(default=365, ge=1, le=3650)

class CertificateOut(BaseModel):

    id: UUID
    common_name: str
    cert_type: str
    rack_id: UUID | None
    serial_number: str
    fingerprint_sha256: str
    issuer_cn: str
    certificate_pem: str
    not_before: TimestampOut
    not_after: TimestampOut
    status: str
    effective_status: str
    days_remaining: int
    revoked_at: TimestampOut | None
    created_at: TimestampOut

class CertificateIssuedOut(CertificateOut):

    private_key_pem: str
