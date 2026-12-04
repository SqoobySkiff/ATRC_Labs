from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_request_context, require_roles
from app.api.v1.mappers import to_user_out
from app.core.i18n import LocalizationService
from app.db.session import get_db_session
from app.models.certificate import ManagedCertificate
from app.models.enums import UserRole
from app.models.user import User
from app.schemas.admin import (
    AdminResetPasswordRequest,
    AdminUserCreateRequest,
    AdminUserStatusRequest,
    AuditLogOut,
    BackupMetadataOut,
    CertificateIssuedOut,
    CertificateIssueRequest,
    CertificateOut,
    CertificateRotateRequest,
    RetentionPurgeRequest,
    RetentionPurgeResponse,
    SystemExportOut,
    SystemHealthOverviewOut,
    SystemImportRequest,
    SystemImportResponse,
)
from app.schemas.common import LocalizedMessageOut, RequestContext, build_timestamp_out
from app.schemas.user import UserOut
from app.services.admin_service import AdminService
from app.services.certificate_service import CertificateService

admin_router = APIRouter(
    prefix="/admin",
    tags=["Адміністрування та сертифікати (Admin)"],
)

def _to_cert_out(cert: ManagedCertificate, ctx: RequestContext) -> CertificateOut:
    eff_status, days_remaining = CertificateService.compute_effective_status(cert)
    return CertificateOut(
        id=cert.id,
        common_name=cert.common_name,
        cert_type=cert.cert_type,
        rack_id=cert.rack_id,
        serial_number=cert.serial_number,
        fingerprint_sha256=cert.fingerprint_sha256,
        issuer_cn=cert.issuer_cn,
        certificate_pem=cert.certificate_pem,
        not_before=build_timestamp_out(cert.not_before, ctx),
        not_after=build_timestamp_out(cert.not_after, ctx),
        status=cert.status,
        effective_status=eff_status,
        days_remaining=days_remaining,
        revoked_at=build_timestamp_out(cert.revoked_at, ctx),
        created_at=build_timestamp_out(cert.created_at, ctx),
    )

@admin_router.post(
    "/users",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
    summary="Створення облікового запису користувача з призначенням ролі (ADMIN)",
)
def admin_create_user(
    payload: AdminUserCreateRequest,
    admin_user: User = Depends(require_roles(UserRole.ADMIN.value)),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> UserOut:
    user = AdminService(session).create_staff_user(
        email=payload.email,
        full_name=payload.full_name,
        password=payload.password,
        role=payload.role,
        preferred_locale=payload.preferred_locale,
        unit_system=payload.unit_system,
        tz_name=payload.timezone,
        actor_user=admin_user,
    )
    return to_user_out(user, ctx)

@admin_router.patch(
    "/users/{user_id}/status",
    response_model=UserOut,
    summary="Блокування або активація користувача (ADMIN)",
)
def admin_set_user_status(
    user_id: UUID,
    payload: AdminUserStatusRequest,
    admin_user: User = Depends(require_roles(UserRole.ADMIN.value)),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> UserOut:
    user = AdminService(session).set_user_active_status(
        user_id=user_id,
        is_active=payload.is_active,
        actor_user=admin_user,
    )
    return to_user_out(user, ctx)

@admin_router.post(
    "/users/{user_id}/reset-password",
    response_model=LocalizedMessageOut,
    summary="Адміністративне скидання пароля користувача (ADMIN)",
)
def admin_reset_password(
    user_id: UUID,
    payload: AdminResetPasswordRequest,
    admin_user: User = Depends(require_roles(UserRole.ADMIN.value)),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> LocalizedMessageOut:
    AdminService(session).reset_user_password(
        user_id=user_id,
        new_password=payload.new_password,
        actor_user=admin_user,
    )
    return LocalizedMessageOut(
        message=LocalizationService.translate("user_password_reset", ctx.locale),
        locale=ctx.locale,
    )

@admin_router.get(
    "/audit-logs",
    response_model=list[AuditLogOut],
    summary="Фільтрований журнал аудиту операцій безпеки (ADMIN)",
)
def list_audit_logs(
    action_type: str | None = Query(default=None),
    actor_user_id: UUID | None = Query(default=None),
    since: datetime | None = Query(default=None),
    until: datetime | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    _admin: User = Depends(require_roles(UserRole.ADMIN.value)),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> list[AuditLogOut]:
    rows = AdminService(session).list_audit_logs(
        action_type=action_type,
        actor_user_id=actor_user_id,
        since=since,
        until=until,
        limit=limit,
    )
    return [
        AuditLogOut(
            id=row.id,
            actor_user_id=row.actor_user_id,
            action_type=row.action_type,
            target_entity=row.target_entity,
            details_json=row.details_json,
            created_at=build_timestamp_out(row.created_at, ctx),
        )
        for row in rows
    ]

@admin_router.get(
    "/system/health",
    response_model=SystemHealthOverviewOut,
    summary="Розширена діагностика стану БД, стелажів, WebSocket та сертифікатів (ADMIN)",
)
def admin_system_health(
    _admin: User = Depends(require_roles(UserRole.ADMIN.value)),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> SystemHealthOverviewOut:
    info = AdminService(session).get_system_health()
    return SystemHealthOverviewOut(
        status=info["status"],
        checked_at=build_timestamp_out(info["checked_at_utc"], ctx),
        table_row_counts=info["table_row_counts"],
        racks_total=info["racks_total"],
        racks_online=info["racks_online"],
        open_discrepancies=info["open_discrepancies"],
        active_ws_connections=info["active_ws_connections"],
        active_certificates=info["active_certificates"],
        expiring_soon_certificates=info["expiring_soon_certificates"],
    )

@admin_router.post(
    "/maintenance/purge-expired",
    response_model=RetentionPurgeResponse,
    summary="Застосування політики утримання даних (dry-run або очищення, ADMIN)",
)
def admin_purge_expired(
    payload: RetentionPurgeRequest,
    admin_user: User = Depends(require_roles(UserRole.ADMIN.value)),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> RetentionPurgeResponse:
    res = AdminService(session).purge_expired_data(
        actor_user=admin_user,
        dry_run=payload.dry_run,
        telemetry_retention_days=payload.telemetry_retention_days,
        archive_retention_days=payload.archive_retention_days,
        include_archives=payload.include_archives,
    )
    return RetentionPurgeResponse(
        dry_run=res["dry_run"],
        telemetry_retention_days=res["telemetry_retention_days"],
        archive_retention_days=res["archive_retention_days"],
        telemetry_readings_affected=res["telemetry_readings_affected"],
        state_transitions_affected=res["state_transitions_affected"],
        placement_events_affected=res["placement_events_affected"],
        executed_at=build_timestamp_out(res["executed_at_utc"], ctx),
        message=LocalizationService.translate("retention_purged", ctx.locale),
    )

@admin_router.post(
    "/backups",
    response_model=BackupMetadataOut,
    status_code=status.HTTP_201_CREATED,
    summary="Створення резервної копії конфігурації та каталогів із SHA-256 (ADMIN)",
)
def admin_create_backup(
    admin_user: User = Depends(require_roles(UserRole.ADMIN.value)),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> BackupMetadataOut:
    meta = AdminService(session).create_backup(actor_user=admin_user)
    return BackupMetadataOut(
        backup_id=meta["backup_id"],
        filename=meta["filename"],
        size_bytes=meta["size_bytes"],
        sha256_checksum=meta["sha256_checksum"],
        created_at=build_timestamp_out(meta["created_at_utc"], ctx),
        settings_count=meta["settings_count"],
        items_count=meta["items_count"],
        racks_count=meta["racks_count"],
    )

@admin_router.get(
    "/backups",
    response_model=list[BackupMetadataOut],
    summary="Перелік доступних резервних копій (ADMIN)",
)
def admin_list_backups(
    _admin: User = Depends(require_roles(UserRole.ADMIN.value)),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> list[BackupMetadataOut]:
    rows = AdminService(session).list_backups()
    return [
        BackupMetadataOut(
            backup_id=meta["backup_id"],
            filename=meta["filename"],
            size_bytes=meta["size_bytes"],
            sha256_checksum=meta["sha256_checksum"],
            created_at=build_timestamp_out(meta["created_at_utc"], ctx),
            settings_count=meta["settings_count"],
            items_count=meta["items_count"],
            racks_count=meta["racks_count"],
        )
        for meta in rows
    ]

@admin_router.get(
    "/backups/{backup_id}",
    response_model=SystemExportOut,
    summary="Завантаження резервної копії за ідентифікатором (ADMIN)",
)
def admin_download_backup(
    backup_id: str,
    _admin: User = Depends(require_roles(UserRole.ADMIN.value)),
    session: Session = Depends(get_db_session),
) -> SystemExportOut:
    bundle = AdminService(session).load_backup_bundle(backup_id)
    return SystemExportOut(**bundle)

@admin_router.get(
    "/export",
    response_model=SystemExportOut,
    summary="Експорт налаштувань та каталогів системи у JSON із контрольною сумою SHA-256 (ADMIN)",
)
def admin_export_data(
    include_settings: bool = Query(default=True),
    include_items: bool = Query(default=True),
    include_racks: bool = Query(default=True),
    admin_user: User = Depends(require_roles(UserRole.ADMIN.value)),
    session: Session = Depends(get_db_session),
) -> SystemExportOut:
    bundle = AdminService(session).export_bundle(
        actor_user=admin_user,
        include_settings=include_settings,
        include_items=include_items,
        include_racks=include_racks,
    )
    return SystemExportOut(**bundle)

@admin_router.post(
    "/import",
    response_model=SystemImportResponse,
    summary="Атомарний транзакційний імпорт налаштувань і каталогів (ADMIN)",
)
def admin_import_data(
    payload: SystemImportRequest,
    admin_user: User = Depends(require_roles(UserRole.ADMIN.value)),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> SystemImportResponse:
    res = AdminService(session).import_bundle(
        data=payload.data,
        actor_user=admin_user,
        expected_checksum=payload.sha256_checksum,
        dry_run=payload.dry_run,
    )
    return SystemImportResponse(
        dry_run=res["dry_run"],
        sha256_checksum=res["sha256_checksum"],
        settings_upserted=res["settings_upserted"],
        items_created=res["items_created"],
        items_updated=res["items_updated"],
        racks_updated=res["racks_updated"],
        message=LocalizationService.translate("import_completed", ctx.locale),
    )

@admin_router.get(
    "/certificates",
    response_model=list[CertificateOut],
    summary="Реєстр TLS та IoT X.509-сертифікатів із контролем терміну дії (ADMIN)",
)
def admin_list_certificates(
    _admin: User = Depends(require_roles(UserRole.ADMIN.value)),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> list[CertificateOut]:
    certs = CertificateService(session).list_certificates()
    return [_to_cert_out(c, ctx) for c in certs]

@admin_router.post(
    "/certificates/issue",
    response_model=CertificateIssuedOut,
    status_code=status.HTTP_201_CREATED,
    summary="Випуск нового X.509-сертифіката для сервера або стелажа ESP32 (ADMIN)",
)
def admin_issue_certificate(
    payload: CertificateIssueRequest,
    admin_user: User = Depends(require_roles(UserRole.ADMIN.value)),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> CertificateIssuedOut:
    cert, key_pem = CertificateService(session).issue_certificate(
        common_name=payload.common_name,
        cert_type=payload.cert_type,
        actor_user=admin_user,
        validity_days=payload.validity_days,
        rack_id=payload.rack_id,
    )
    base = _to_cert_out(cert, ctx)
    return CertificateIssuedOut(**base.model_dump(), private_key_pem=key_pem)

@admin_router.post(
    "/certificates/{cert_id}/revoke",
    response_model=CertificateOut,
    summary="Відкликання X.509-сертифіката (ADMIN)",
)
def admin_revoke_certificate(
    cert_id: UUID,
    admin_user: User = Depends(require_roles(UserRole.ADMIN.value)),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> CertificateOut:
    cert = CertificateService(session).revoke_certificate(cert_id=cert_id, actor_user=admin_user)
    return _to_cert_out(cert, ctx)

@admin_router.post(
    "/certificates/{cert_id}/rotate",
    response_model=CertificateIssuedOut,
    summary="Ротація X.509-сертифіката з атомарним відкликанням попереднього (ADMIN)",
)
def admin_rotate_certificate(
    cert_id: UUID,
    payload: CertificateRotateRequest,
    admin_user: User = Depends(require_roles(UserRole.ADMIN.value)),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> CertificateIssuedOut:
    _old, new_cert, key_pem = CertificateService(session).rotate_certificate(
        cert_id=cert_id,
        actor_user=admin_user,
        validity_days=payload.validity_days,
    )
    base = _to_cert_out(new_cert, ctx)
    return CertificateIssuedOut(**base.model_dump(), private_key_pem=key_pem)
