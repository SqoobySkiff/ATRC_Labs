from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_request_context, require_roles, verify_device_token
from app.api.v1.mappers import to_setting_out, to_transition_out
from app.core.exceptions import EntityNotFoundError
from app.db.session import get_db_session
from app.models.enums import AuditActionType, UserRole
from app.models.rack import Rack
from app.models.user import User
from app.repositories.journal_repository import JournalRepository, SettingsRepository
from app.repositories.rack_repository import CellRepository, RackRepository
from app.schemas.common import RequestContext, build_length_out
from app.schemas.telemetry import (
    DeviceCalibrationRequest,
    DeviceCalibrationResponse,
    DeviceCommandReportRequest,
    DeviceCommandResponse,
    DeviceConfigResponse,
    StateTransitionOut,
    SystemSettingOut,
    SystemSettingUpdateRequest,
    TelemetryBatchRequest,
    TelemetryBatchResponse,
    TelemetryStreamRequest,
    TelemetryStreamResponse,
)
from app.services.calibration_job_manager import calibration_job_manager
from app.services.telemetry_service import TelemetryService
from app.services.ws_manager import ws_manager

telemetry_router = APIRouter(prefix="/telemetry", tags=["Телеметрія ESP32 (Telemetry)"])
journals_router = APIRouter(tags=["Архіви та журнали читання (Journals)"])
settings_router = APIRouter(prefix="/settings", tags=["Системні налаштування (Settings)"])
health_router = APIRouter(tags=["Стан системи (Health)"])
ws_router = APIRouter(tags=["WebSocket трансляція (Live)"])

@telemetry_router.get(
    "/config",
    response_model=DeviceConfigResponse,
    status_code=status.HTTP_200_OK,
    summary="Отримання конфігурації комірок та UTC часу для ESP32",
)
def get_device_config(
    firmware_version: str | None = Query(default=None, min_length=1, max_length=32),
    ble_mac_address: str | None = Query(default=None, min_length=11, max_length=32),
    rack: Rack = Depends(verify_device_token),
    session: Session = Depends(get_db_session),
) -> DeviceConfigResponse:
    return TelemetryService(session).get_device_config(
        authenticated_rack=rack,
        firmware_version=firmware_version,
        ble_mac_address=ble_mac_address,
    )

@telemetry_router.post(
    "/calibration",
    response_model=DeviceCalibrationResponse,
    status_code=status.HTTP_200_OK,
    summary="Синхронізація локального калібрування комірки з ESP32",
)
async def sync_device_calibration(
    payload: DeviceCalibrationRequest,
    rack: Rack = Depends(verify_device_token),
    session: Session = Depends(get_db_session),
) -> DeviceCalibrationResponse:
    return await TelemetryService(session).ingest_device_calibration(
        authenticated_rack=rack,
        payload=payload,
    )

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
    reading, cell_code, transition_recorded, physical_state = await TelemetryService(session).ingest_stream(
        authenticated_rack=rack,
        payload=payload,
    )
    return TelemetryStreamResponse(
        reading_id=reading.id,
        cell_id=reading.cell_id,
        cell_code=cell_code,
        physical_state=physical_state,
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

@telemetry_router.get(
    "/commands",
    response_model=DeviceCommandResponse,
    status_code=status.HTTP_200_OK,
    summary="Опитування черги віддалених команд ESP32 (зокрема 25-точкового калібрування)",
)
async def poll_device_commands(
    firmware_version: str | None = Query(default=None, min_length=1, max_length=32),
    rack: Rack = Depends(verify_device_token),
    session: Session = Depends(get_db_session),
) -> DeviceCommandResponse:
    rack.last_seen_at = datetime.now(timezone.utc)
    if firmware_version:
        rack.firmware_version = firmware_version.strip()
    RackRepository(session).commit_changes(rack)

    cmd, updated_job = calibration_job_manager.poll_pending_command(str(rack.id))
    if updated_job is not None:
        await ws_manager.broadcast(
            [str(rack.id), rack.code],
            {"event": "CALIBRATION_JOB_UPDATED", "rack_code": rack.code, "job": updated_job},
        )
    return DeviceCommandResponse(**cmd)

@telemetry_router.post(
    "/commands/report",
    status_code=status.HTTP_200_OK,
    summary="Звіт ESP32 про помилку або стан виконання віддаленої команди",
)
async def report_device_command_status(
    payload: DeviceCommandReportRequest,
    rack: Rack = Depends(verify_device_token),
    session: Session = Depends(get_db_session),
) -> dict:
    cell = CellRepository(session).get_by_rack_and_sensor_code(rack.id, payload.cell_code)
    prev_base = cell.baseline_mm if cell is not None else 300
    updated_job = None
    if payload.status == "FAILED":
        updated_job = calibration_job_manager.record_cell_result(
            rack_id=str(rack.id),
            sensor_code=payload.cell_code,
            prev_baseline_mm=prev_base,
            new_baseline_mm=None,
            sample_sigma_mm=None,
            success=False,
            error=payload.reason or "CALIBRATION_FAILED",
        )
    if updated_job is not None:
        await ws_manager.broadcast(
            [str(rack.id), rack.code],
            {"event": "CALIBRATION_JOB_UPDATED", "rack_code": rack.code, "job": updated_job},
        )
    return {"status": "ok", "job": updated_job}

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
