from datetime import date, datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_request_context, require_roles, verify_device_token
from app.api.v1.mappers import to_discrepancy_out, to_setting_out, to_transition_out
from app.core.exceptions import EntityNotFoundError
from app.db.session import get_db_session
from app.models.enums import AuditActionType, UserRole
from app.models.rack import Rack
from app.models.user import User
from app.repositories.journal_repository import JournalRepository, SettingsRepository
from app.schemas.common import RequestContext, build_length_out
from app.schemas.telemetry import (
    DiscrepancyOut,
    StateTransitionOut,
    SystemSettingOut,
    SystemSettingUpdateRequest,
    TelemetryBatchRequest,
    TelemetryBatchResponse,
    TelemetryStreamRequest,
    TelemetryStreamResponse,
    UsageAggregateOut,
)
from app.services.telemetry_service import TelemetryService
from app.services.ws_manager import ws_manager

telemetry_router = APIRouter(prefix="/telemetry", tags=["Телеметрія ESP32 (Telemetry)"])
journals_router = APIRouter(tags=["Архіви та журнали читання (Journals)"])
settings_router = APIRouter(prefix="/settings", tags=["Системні налаштування (Settings)"])
health_router = APIRouter(tags=["Стан системи (Health)"])
ws_router = APIRouter(tags=["WebSocket трансляція (Live)"])

@telemetry_router.post(
    "/stream",
    response_model=TelemetryStreamResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Прийом потокового виміру відстані від ESP32",
)
async def ingest_stream_telemetry(
    payload: TelemetryStreamRequest,
    rack: Rack = Depends(verify_device_token),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> TelemetryStreamResponse:
    reading, cell_code, transition_recorded = await TelemetryService(session).ingest_stream(
        authenticated_rack=rack,
        payload=payload,
    )
    return TelemetryStreamResponse(
        reading_id=reading.id,
        cell_id=reading.cell_id,
        cell_code=cell_code,
        physical_state="OCCUPIED" if reading.is_present else "EMPTY",
        transition_recorded=transition_recorded,
        estimated_height=build_length_out(reading.estimated_height_mm, ctx),
    )

@telemetry_router.post(
    "/batch",
    response_model=TelemetryBatchResponse,
    status_code=status.HTTP_200_OK,
    summary="Прийом пакетної телеметрії та переходів з офлайн-буфера ESP32",
)
async def ingest_batch_telemetry(
    payload: TelemetryBatchRequest,
    rack: Rack = Depends(verify_device_token),
    session: Session = Depends(get_db_session),
) -> TelemetryBatchResponse:
    return await TelemetryService(session).ingest_batch(authenticated_rack=rack, payload=payload)

@journals_router.get(
    "/transitions",
    response_model=list[StateTransitionOut],
    summary="Архів фізичних переходів стану комірок",
)
def list_state_transitions(
    cell_id: UUID | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    _user: User = Depends(get_current_user),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> list[StateTransitionOut]:
    rows = JournalRepository(session).list_transitions(cell_id=cell_id, limit=limit)
    return [to_transition_out(row, ctx) for row in rows]

@journals_router.get(
    "/analytics/aggregates",
    response_model=list[UsageAggregateOut],
    summary="Читання агрегатів використання комірок",
)
def list_usage_aggregates(
    cell_id: UUID | None = Query(default=None),
    period_date: date | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    _user: User = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> list[UsageAggregateOut]:
    rows = JournalRepository(session).list_usage_aggregates(
        cell_id=cell_id,
        period_date=period_date,
        limit=limit,
    )
    return [
        UsageAggregateOut(
            id=r.id,
            cell_id=r.cell_id,
            period_date=r.period_date,
            period_hour=r.period_hour,
            occupancy_rate_pct=r.occupancy_rate_pct,
            idle_booking_ratio_pct=r.idle_booking_ratio_pct,
            space_utilization_pct=r.space_utilization_pct,
            turnover_count=r.turnover_count,
            avg_duration_sec=r.avg_duration_sec,
            discrepancy_count=r.discrepancy_count,
        )
        for r in rows
    ]

@journals_router.get(
    "/discrepancies",
    response_model=list[DiscrepancyOut],
    summary="Журнал виявлених розбіжностей (читання у ЛР2)",
)
def list_discrepancies(
    cell_id: UUID | None = Query(default=None),
    disc_status: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=100, ge=1, le=500),
    _user: User = Depends(get_current_user),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> list[DiscrepancyOut]:
    rows = JournalRepository(session).list_discrepancies(
        cell_id=cell_id,
        status=disc_status,
        limit=limit,
    )
    return [to_discrepancy_out(row, ctx) for row in rows]

@settings_router.get("", response_model=list[SystemSettingOut], summary="Перелік системних налаштувань")
def list_system_settings(
    _admin: User = Depends(require_roles(UserRole.ADMIN.value, UserRole.LAB_MANAGER.value)),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> list[SystemSettingOut]:
    rows = SettingsRepository(session).list_all_settings()
    return [to_setting_out(row, ctx) for row in rows]

@settings_router.put(
    "/{setting_key}",
    response_model=SystemSettingOut,
    summary="Оновлення значення системного параметра (ADMIN)",
)
def update_system_setting(
    setting_key: str,
    payload: SystemSettingUpdateRequest,
    admin_user: User = Depends(require_roles(UserRole.ADMIN.value)),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> SystemSettingOut:
    repo = SettingsRepository(session)
    setting = repo.get_by_key(setting_key)
    if setting is None:
        raise EntityNotFoundError(detail=setting_key)
    setting.value_json = payload.value_json
    if payload.category is not None:
        setting.category = payload.category
    if payload.description_uk is not None:
        setting.description_uk = payload.description_uk
    setting.updated_by_id = admin_user.id
    repo.record_audit_event(
        action_type=AuditActionType.SETTING_UPDATED.value,
        target_entity=f"setting:{setting.key}",
        actor_user_id=admin_user.id,
        details_json=payload.value_json,
    )
    repo.commit_changes(setting)
    return to_setting_out(setting, ctx)

@health_router.get("/health", summary="Перевірка стану API та підключення до PostgreSQL")
def health_check(session: Session = Depends(get_db_session)) -> dict:
    session.execute(text("SELECT 1"))
    return {
        "status": "ok",
        "database": "connected",
        "timestamp_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    }

@ws_router.websocket("/ws/v1/racks/{rack_key}/live")
async def rack_live_websocket(websocket: WebSocket, rack_key: str) -> None:
    await ws_manager.connect(rack_key, websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(rack_key, websocket)
