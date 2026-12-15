from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_request_context, require_roles
from app.api.v1.mappers import (
    to_calibration_log_out,
    to_cell_out,
    to_item_out,
    to_rack_out,
)
from app.core.exceptions import ValidationRuleError
from app.db.session import get_db_session
from app.models.enums import CellPhysicalState, UserRole
from app.models.user import User
from app.schemas.common import RequestContext
from app.schemas.rack import (
    CalibrationLogOut,
    CalibrationRequest,
    CellOut,
    CellQrLookupOut,
    CellUpdateRequest,
    ItemCreateRequest,
    ItemOut,
    ItemUpdateRequest,
    RackCreateRequest,
    RackLayoutUpdateRequest,
    RackOut,
    RackSchemeOut,
    RackUpdateRequest,
    RackWithTokenOut,
    RemoteCalibrationJobOut,
    RemoteCalibrationRequest,
)
from app.services.calibration_job_manager import calibration_job_manager
from app.services.cell_service import CellService, ItemService
from app.services.rack_service import RackService
from app.services.ws_manager import ws_manager

racks_router = APIRouter(prefix="/racks", tags=["Стелажі та 2D-схема (Racks)"])
cells_router = APIRouter(prefix="/cells", tags=["Комірки, QR та BLE-калібрування (Cells)"])
items_router = APIRouter(prefix="/items", tags=["Каталог предметів (Items)"])

@racks_router.get("", response_model=list[RackOut], summary="Перелік усіх стелажів")
def list_racks(
    _user: User = Depends(get_current_user),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> list[RackOut]:
    return [to_rack_out(r, ctx) for r in RackService(session).list_racks()]

@racks_router.post(
    "",
    response_model=RackWithTokenOut,
    status_code=status.HTTP_201_CREATED,
    summary="Реєстрація нового стелажа з автоматичною генерацією комірок",
)
def create_rack(
    payload: RackCreateRequest,
    _admin: User = Depends(require_roles(UserRole.ADMIN.value, UserRole.LAB_MANAGER.value)),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> RackWithTokenOut:
    rack, raw_token = RackService(session).create_rack(payload)
    base_out = to_rack_out(rack, ctx)
    return RackWithTokenOut(**base_out.model_dump(), device_token=raw_token)

@racks_router.get("/{rack_id}", response_model=RackOut, summary="Метадані стелажа за ID")
def get_rack(
    rack_id: UUID,
    _user: User = Depends(get_current_user),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> RackOut:
    return to_rack_out(RackService(session).get_rack(rack_id), ctx)

@racks_router.patch("/{rack_id}", response_model=RackOut, summary="Оновлення параметрів стелажа")
def update_rack(
    rack_id: UUID,
    payload: RackUpdateRequest,
    _admin: User = Depends(require_roles(UserRole.ADMIN.value, UserRole.LAB_MANAGER.value)),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> RackOut:
    return to_rack_out(RackService(session).update_rack(rack_id, payload), ctx)

@racks_router.get(
    "/{rack_id}/scheme",
    response_model=RackSchemeOut,
    summary="Повна 2D-схема комірок стелажа",
)
def get_rack_scheme(
    rack_id: UUID,
    _user: User = Depends(get_current_user),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> RackSchemeOut:
    rack = RackService(session).get_rack_scheme(rack_id)
    ordered_cells = sorted(rack.cells, key=lambda c: (c.row_index, c.col_index))
    return RackSchemeOut(
        rack=to_rack_out(rack, ctx),
        cells=[to_cell_out(cell, rack.code, ctx) for cell in ordered_cells],
    )

@racks_router.put(
    "/{rack_id}/layout",
    response_model=RackSchemeOut,
    summary="Оновлення 2D-сітки та прив'язки датчиків стелажа",
)
async def update_rack_layout(
    rack_id: UUID,
    payload: RackLayoutUpdateRequest,
    admin_user: User = Depends(require_roles(UserRole.ADMIN.value, UserRole.LAB_MANAGER.value)),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> RackSchemeOut:
    rack = RackService(session).update_rack_layout(rack_id, payload, admin_user.id)
    ordered_cells = sorted(rack.cells, key=lambda c: (c.row_index, c.col_index))
    await ws_manager.broadcast(
        [str(rack.id), rack.code],
        {"event": "RACK_LAYOUT_UPDATED", "rack_code": rack.code},
    )
    return RackSchemeOut(
        rack=to_rack_out(rack, ctx),
        cells=[to_cell_out(cell, rack.code, ctx) for cell in ordered_cells],
    )

@racks_router.post(
    "/{rack_id}/regenerate-device-token",
    response_model=RackWithTokenOut,
    summary="Перевипуск секретного токена ESP32",
)
def regenerate_device_token(
    rack_id: UUID,
    admin_user: User = Depends(require_roles(UserRole.ADMIN.value)),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> RackWithTokenOut:
    rack, raw_token = RackService(session).regenerate_device_token(rack_id, admin_user.id)
    base_out = to_rack_out(rack, ctx)
    return RackWithTokenOut(**base_out.model_dump(), device_token=raw_token)

@racks_router.post(
    "/{rack_id}/calibrate-remote",
    response_model=RemoteCalibrationJobOut,
    summary="Запуск віддаленого 25-точкового калібрування на ESP32",
)
async def start_remote_calibration(
    rack_id: UUID,
    payload: RemoteCalibrationRequest | None = None,
    _admin: User = Depends(
        require_roles(UserRole.ADMIN.value, UserRole.LAB_MANAGER.value, UserRole.TECHNICIAN.value)
    ),
    session: Session = Depends(get_db_session),
) -> RemoteCalibrationJobOut:
    req = payload or RemoteCalibrationRequest()
    rack = RackService(session).get_rack_scheme(rack_id)
    if req.cell_ids:
        requested = set(req.cell_ids)
        target_cells = [c for c in rack.cells if c.id in requested]
    elif req.only_empty:
        target_cells = [c for c in rack.cells if c.physical_state == CellPhysicalState.EMPTY.value]
    else:
        target_cells = list(rack.cells)

    if not target_cells:
        raise ValidationRuleError(detail="No eligible empty cells selected for calibration")

    job = calibration_job_manager.start_job(str(rack.id), rack.code, target_cells)
    await ws_manager.broadcast(
        [str(rack.id), rack.code],
        {"event": "CALIBRATION_JOB_UPDATED", "rack_code": rack.code, "job": job},
    )
    return RemoteCalibrationJobOut(**job)

@racks_router.get(
    "/{rack_id}/calibrate-remote",
    response_model=RemoteCalibrationJobOut | None,
    summary="Статус поточного віддаленого калібрування ESP32",
)
def get_remote_calibration_status(
    rack_id: UUID,
    _user: User = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> RemoteCalibrationJobOut | None:
    rack = RackService(session).get_rack(rack_id)
    job = calibration_job_manager.get_job(str(rack.id))
    return RemoteCalibrationJobOut(**job) if job is not None else None

@racks_router.delete(
    "/{rack_id}/calibrate-remote",
    response_model=RemoteCalibrationJobOut | None,
    summary="Скасування віддаленого калібрування ESP32",
)
async def cancel_remote_calibration(
    rack_id: UUID,
    _admin: User = Depends(
        require_roles(UserRole.ADMIN.value, UserRole.LAB_MANAGER.value, UserRole.TECHNICIAN.value)
    ),
    session: Session = Depends(get_db_session),
) -> RemoteCalibrationJobOut | None:
    rack = RackService(session).get_rack(rack_id)
    job = calibration_job_manager.cancel_job(str(rack.id))
    if job is not None:
        await ws_manager.broadcast(
            [str(rack.id), rack.code],
            {"event": "CALIBRATION_JOB_UPDATED", "rack_code": rack.code, "job": job},
        )
    return RemoteCalibrationJobOut(**job) if job is not None else None

@cells_router.get(
    "/by-qr/{qr_token}",
    response_model=CellQrLookupOut,
    summary="Пошук комірки та активного бронювання за QR-токеном",
)
def lookup_cell_by_qr(
    qr_token: str,
    _user: User = Depends(get_current_user),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> CellQrLookupOut:
    cell, rack_code, booking = CellService(session).lookup_by_qr(qr_token)
    expected_item_name = None
    expected_item_height = None
    if booking is not None and booking.item is not None:
        expected_item_name = booking.item.name_uk if ctx.locale == "uk" else booking.item.name_en
        from app.schemas.common import build_length_out

        expected_item_height = build_length_out(booking.item.expected_height_mm, ctx)

    return CellQrLookupOut(
        cell=to_cell_out(cell, rack_code, ctx),
        active_booking_id=booking.id if booking else None,
        active_booking_status=booking.status if booking else None,
        expected_item_name=expected_item_name,
        expected_item_height=expected_item_height,
    )

@cells_router.get("/{cell_id}", response_model=CellOut, summary="Отримання даних комірки")
def get_cell(
    cell_id: UUID,
    _user: User = Depends(get_current_user),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> CellOut:
    cell, rack_code = CellService(session).get_cell_with_rack(cell_id)
    return to_cell_out(cell, rack_code, ctx)

@cells_router.patch("/{cell_id}", response_model=CellOut, summary="Оновлення параметрів комірки")
def update_cell(
    cell_id: UUID,
    payload: CellUpdateRequest,
    _admin: User = Depends(require_roles(UserRole.ADMIN.value, UserRole.LAB_MANAGER.value)),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> CellOut:
    cell, rack_code = CellService(session).update_cell(cell_id, payload)
    return to_cell_out(cell, rack_code, ctx)

@cells_router.post(
    "/{cell_id}/calibration",
    response_model=CalibrationLogOut,
    summary="Синхронізація параметрів BLE-калібрування датчика",
)
def calibrate_cell(
    cell_id: UUID,
    payload: CalibrationRequest,
    tech_user: User = Depends(
        require_roles(UserRole.ADMIN.value, UserRole.LAB_MANAGER.value, UserRole.TECHNICIAN.value)
    ),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> CalibrationLogOut:
    _cell, _rack_code, log_entry = CellService(session).apply_calibration(
        cell_id=cell_id,
        payload=payload,
        actor_user_id=tech_user.id,
    )
    return to_calibration_log_out(log_entry, ctx)

@cells_router.get(
    "/{cell_id}/calibration-logs",
    response_model=list[CalibrationLogOut],
    summary="Історія калібрувань датчика комірки",
)
def get_calibration_logs(
    cell_id: UUID,
    _user: User = Depends(get_current_user),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> list[CalibrationLogOut]:
    logs = CellService(session).list_calibration_logs(cell_id)
    return [to_calibration_log_out(entry, ctx) for entry in logs]

@items_router.get("", response_model=list[ItemOut], summary="Перелік предметів каталогу (сортування за локаллю)")
def list_items(
    include_inactive: bool = Query(default=False),
    _user: User = Depends(get_current_user),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> list[ItemOut]:
    items = ItemService(session).list_items(locale=ctx.locale, include_inactive=include_inactive)
    return [to_item_out(item, ctx) for item in items]

@items_router.post(
    "",
    response_model=ItemOut,
    status_code=status.HTTP_201_CREATED,
    summary="Додавання предмета в каталог",
)
def create_item(
    payload: ItemCreateRequest,
    _admin: User = Depends(require_roles(UserRole.ADMIN.value, UserRole.LAB_MANAGER.value)),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> ItemOut:
    item = ItemService(session).create_item(payload)
    return to_item_out(item, ctx)

@items_router.get("/{item_id}", response_model=ItemOut, summary="Картка предмета каталогу")
def get_item(
    item_id: UUID,
    _user: User = Depends(get_current_user),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> ItemOut:
    return to_item_out(ItemService(session).get_item(item_id), ctx)

@items_router.patch("/{item_id}", response_model=ItemOut, summary="Оновлення предмета каталогу")
def update_item(
    item_id: UUID,
    payload: ItemUpdateRequest,
    _admin: User = Depends(require_roles(UserRole.ADMIN.value, UserRole.LAB_MANAGER.value)),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> ItemOut:
    return to_item_out(ItemService(session).update_item(item_id, payload), ctx)

@items_router.delete(
    "/{item_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Деактивація предмета каталогу",
)
def delete_item(
    item_id: UUID,
    _admin: User = Depends(require_roles(UserRole.ADMIN.value, UserRole.LAB_MANAGER.value)),
    session: Session = Depends(get_db_session),
) -> None:
    ItemService(session).deactivate_item(item_id)
