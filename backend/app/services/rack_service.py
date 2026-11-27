import secrets
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.constants import (
    DEFAULT_DEBOUNCE_MS,
    DEFAULT_HYSTERESIS_MM,
    DEFAULT_THRESHOLD_DELTA_MM,
)
from app.core.exceptions import DuplicateEntityError, EntityNotFoundError
from app.core.security import DeviceTokenManager
from app.models.cell import Cell
from app.models.enums import AuditActionType, CellLogicalStatus, CellPhysicalState
from app.models.rack import Rack
from app.repositories.journal_repository import SettingsRepository
from app.repositories.rack_repository import RackRepository
from app.schemas.rack import RackCreateRequest, RackUpdateRequest

def resolve_fsm_and_color(physical_state: str, logical_status: str) -> tuple[str, str]:
    if physical_state == CellPhysicalState.CALIBRATING.value or logical_status == CellLogicalStatus.SYSTEM_LOCKED.value:
        return "CALIBRATING_OFFLINE", "GRAY"
    if physical_state == CellPhysicalState.EMPTY.value and logical_status == CellLogicalStatus.FREE.value:
        return "FREE_EMPTY", "GREEN"
    if physical_state == CellPhysicalState.EMPTY.value and logical_status == CellLogicalStatus.RESERVED_AWAITING.value:
        return "RESERVED_EMPTY", "BLUE"
    if physical_state == CellPhysicalState.OCCUPIED.value and logical_status == CellLogicalStatus.CONFIRMED_OCCUPIED.value:
        return "OCCUPIED_VERIFIED", "PURPLE"
    if physical_state == CellPhysicalState.OCCUPIED.value and logical_status == CellLogicalStatus.RESERVED_AWAITING.value:
        return "OCCUPIED_UNCONFIRMED", "YELLOW"
    if physical_state == CellPhysicalState.OCCUPIED.value and logical_status == CellLogicalStatus.FREE.value:
        return "ANOMALY_UNEXPECTED_ITEM", "RED"
    if physical_state == CellPhysicalState.EMPTY.value and logical_status == CellLogicalStatus.CONFIRMED_OCCUPIED.value:
        return "ANOMALY_MISSING_ITEM", "RED"
    return "ANOMALY_STATE", "RED"

class RackService:

    def __init__(self, session: Session) -> None:
        self._racks = RackRepository(session)
        self._settings = SettingsRepository(session)
        self._session = session

    def list_racks(self) -> list[Rack]:
        return self._racks.list_all_racks()

    def get_rack(self, rack_id: UUID) -> Rack:
        rack = self._racks.get_by_id(rack_id)
        if rack is None:
            raise EntityNotFoundError(detail=str(rack_id))
        return rack

    def get_rack_scheme(self, rack_id: UUID) -> Rack:
        rack = self._racks.get_with_cells(rack_id)
        if rack is None:
            raise EntityNotFoundError(detail=str(rack_id))
        return rack

    def create_rack(self, payload: RackCreateRequest) -> tuple[Rack, str]:
        if self._racks.get_by_code(payload.code) is not None:
            raise DuplicateEntityError(detail="rack.code")

        raw_token, token_hash = DeviceTokenManager.generate_token()
        rack = Rack(
            code=payload.code.strip(),
            name=payload.name.strip(),
            location=payload.location.strip(),
            rows_count=payload.rows_count,
            cols_count=payload.cols_count,
            ble_mac_address=payload.ble_mac_address.strip().upper(),
            device_token_hash=token_hash,
            firmware_version=payload.firmware_version.strip(),
            status="ONLINE",
        )
        self._session.add(rack)
        self._session.flush()

        for row_idx in range(1, payload.rows_count + 1):
            row_letter = chr(ord("A") + row_idx - 1)
            for col_idx in range(1, payload.cols_count + 1):
                cell_code = f"{row_letter}{col_idx}"
                qr_token = f"qr-{rack.code}-{cell_code.lower()}-{secrets.token_hex(4)}"
                cell = Cell(
                    rack_id=rack.id,
                    cell_code=cell_code,
                    row_index=row_idx,
                    col_index=col_idx,
                    qr_token=qr_token,
                    max_height_mm=payload.default_baseline_mm,
                    baseline_mm=payload.default_baseline_mm,
                    threshold_delta_mm=DEFAULT_THRESHOLD_DELTA_MM,
                    hysteresis_mm=DEFAULT_HYSTERESIS_MM,
                    debounce_ms=DEFAULT_DEBOUNCE_MS,
                    last_distance_mm=payload.default_baseline_mm,
                    physical_state=CellPhysicalState.EMPTY.value,
                    logical_status=CellLogicalStatus.FREE.value,
                )
                self._session.add(cell)

        self._racks.commit_changes(rack)
        return rack, raw_token

    def update_rack(self, rack_id: UUID, payload: RackUpdateRequest) -> Rack:
        rack = self.get_rack(rack_id)
        if payload.name is not None:
            rack.name = payload.name.strip()
        if payload.location is not None:
            rack.location = payload.location.strip()
        if payload.firmware_version is not None:
            rack.firmware_version = payload.firmware_version.strip()
        if payload.status is not None:
            rack.status = payload.status.strip().upper()
        self._racks.commit_changes(rack)
        return rack

    def regenerate_device_token(self, rack_id: UUID, actor_user_id: UUID) -> tuple[Rack, str]:
        rack = self.get_rack(rack_id)
        raw_token, token_hash = DeviceTokenManager.generate_token()
        rack.device_token_hash = token_hash
        self._settings.record_audit_event(
            action_type=AuditActionType.DEVICE_TOKEN_REGENERATED.value,
            target_entity=f"rack:{rack.code}",
            actor_user_id=actor_user_id,
        )
        self._racks.commit_changes(rack)
        return rack, raw_token
