from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.exceptions import DuplicateEntityError, EntityNotFoundError
from app.core.i18n import LocalizationService
from app.models.administration import CalibrationLog
from app.models.booking import Booking
from app.models.cell import Cell
from app.models.enums import AuditActionType
from app.models.item import Item
from app.repositories.booking_repository import BookingRepository
from app.repositories.journal_repository import SettingsRepository
from app.repositories.rack_repository import CellRepository, ItemRepository, RackRepository
from app.schemas.rack import (
    CalibrationRequest,
    CellUpdateRequest,
    ItemCreateRequest,
    ItemUpdateRequest,
)

class CellService:

    def __init__(self, session: Session) -> None:
        self._cells = CellRepository(session)
        self._racks = RackRepository(session)
        self._bookings = BookingRepository(session)
        self._settings = SettingsRepository(session)
        self._session = session

    def get_cell_with_rack(self, cell_id: UUID) -> tuple[Cell, str]:
        cell = self._cells.get_by_id(cell_id)
        if cell is None:
            raise EntityNotFoundError(detail=str(cell_id))
        rack = self._racks.get_by_id(cell.rack_id)
        rack_code = rack.code if rack else "unknown"
        return cell, rack_code

    def lookup_by_qr(self, qr_token: str) -> tuple[Cell, str, Booking | None]:
        cell = self._cells.get_by_qr_token(qr_token)
        if cell is None:
            raise EntityNotFoundError(detail=qr_token)
        active_booking = self._bookings.get_active_booking_for_cell(
            cell_id=cell.id,
            at_time=datetime.now(timezone.utc),
        )
        return cell, cell.rack.code, active_booking

    def list_calibration_logs(self, cell_id: UUID) -> list[CalibrationLog]:
        _ = self.get_cell_with_rack(cell_id)
        return self._cells.list_calibration_logs(cell_id)

    def update_cell(self, cell_id: UUID, payload: CellUpdateRequest) -> tuple[Cell, str]:
        cell, rack_code = self.get_cell_with_rack(cell_id)
        if payload.max_height_mm is not None:
            cell.max_height_mm = payload.max_height_mm
        if payload.logical_status is not None:
            cell.logical_status = payload.logical_status
        self._cells.commit_changes(cell)
        return cell, rack_code

    def apply_calibration(
        self,
        cell_id: UUID,
        payload: CalibrationRequest,
        actor_user_id: UUID,
    ) -> tuple[Cell, str, CalibrationLog]:
        cell, rack_code = self.get_cell_with_rack(cell_id)
        prev_baseline = cell.baseline_mm

        cell.baseline_mm = payload.baseline_mm
        cell.max_height_mm = payload.baseline_mm
        cell.threshold_delta_mm = payload.threshold_delta_mm
        cell.hysteresis_mm = payload.hysteresis_mm
        cell.debounce_ms = payload.debounce_ms

        log_entry = CalibrationLog(
            cell_id=cell.id,
            performed_by_id=actor_user_id,
            prev_baseline_mm=prev_baseline,
            new_baseline_mm=payload.baseline_mm,
            threshold_delta_mm=payload.threshold_delta_mm,
            hysteresis_mm=payload.hysteresis_mm,
            debounce_ms=payload.debounce_ms,
            sample_sigma_mm=payload.sample_sigma_mm,
            source=payload.source,
        )
        self._session.add(log_entry)
        self._settings.record_audit_event(
            action_type=AuditActionType.CELL_CALIBRATED.value,
            target_entity=f"cell:{rack_code}/{cell.cell_code}",
            actor_user_id=actor_user_id,
            details_json={"prev_baseline_mm": prev_baseline, "new_baseline_mm": payload.baseline_mm},
        )
        self._cells.commit_changes(cell)
        self._session.refresh(log_entry)
        return cell, rack_code, log_entry

class ItemService:

    def __init__(self, session: Session) -> None:
        self._items = ItemRepository(session)

    def list_items(self, locale: str, include_inactive: bool = False) -> list[Item]:
        items = self._items.list_active(include_inactive=include_inactive)
        return sorted(
            items,
            key=lambda item: LocalizationService.locale_sort_key(
                item.name_uk if locale == "uk" else item.name_en,
                locale,
            ),
        )

    def get_item(self, item_id: UUID) -> Item:
        item = self._items.get_by_id(item_id)
        if item is None:
            raise EntityNotFoundError(detail=str(item_id))
        return item

    def create_item(self, payload: ItemCreateRequest) -> Item:
        if self._items.get_by_sku(payload.sku) is not None:
            raise DuplicateEntityError(detail="sku")
        item = Item(
            sku=payload.sku.strip(),
            name_uk=payload.name_uk.strip(),
            name_en=payload.name_en.strip(),
            category=payload.category.strip(),
            expected_height_mm=payload.expected_height_mm,
            height_tolerance_mm=payload.height_tolerance_mm,
            description=payload.description,
        )
        return self._items.add_and_commit(item)

    def update_item(self, item_id: UUID, payload: ItemUpdateRequest) -> Item:
        item = self.get_item(item_id)
        if payload.name_uk is not None:
            item.name_uk = payload.name_uk.strip()
        if payload.name_en is not None:
            item.name_en = payload.name_en.strip()
        if payload.category is not None:
            item.category = payload.category.strip()
        if payload.expected_height_mm is not None:
            item.expected_height_mm = payload.expected_height_mm
        if payload.height_tolerance_mm is not None:
            item.height_tolerance_mm = payload.height_tolerance_mm
        if payload.description is not None:
            item.description = payload.description
        if payload.is_active is not None:
            item.is_active = payload.is_active
        self._items.commit_changes(item)
        return item

    def deactivate_item(self, item_id: UUID) -> None:
        item = self.get_item(item_id)
        item.is_active = False
        self._items.commit_changes(item)
