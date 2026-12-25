from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models.booking import Booking, PlacementEvent
from app.models.cell import Cell
from app.models.discrepancy import Discrepancy
from app.models.enums import BookingStatus, DiscrepancyStatus
from app.models.telemetry import StateTransition, TelemetryReading
from app.repositories.base_repository import BaseRepository

class DiscrepancyRepository(BaseRepository[Discrepancy]):

    def __init__(self, session: Session) -> None:
        super().__init__(session, Discrepancy)

    def find_open_by_cell_and_rule(self, cell_id: UUID, rule_code: str) -> Discrepancy | None:
        stmt = (
            select(Discrepancy)
            .where(
                Discrepancy.cell_id == cell_id,
                Discrepancy.rule_code == rule_code,
                Discrepancy.status == DiscrepancyStatus.OPEN.value,
            )
            .order_by(Discrepancy.detected_at.desc())
            .limit(1)
        )
        return self._session.scalar(stmt)

    def list_filtered(
        self,
        cell_id: UUID | None = None,
        rack_id: UUID | None = None,
        status: str | None = None,
        severity: str | None = None,
        rule_code: str | None = None,
        limit: int = 100,
    ) -> list[Discrepancy]:
        stmt = select(Discrepancy)
        if rack_id is not None:
            stmt = stmt.join(Cell, Cell.id == Discrepancy.cell_id).where(Cell.rack_id == rack_id)
        if cell_id is not None:
            stmt = stmt.where(Discrepancy.cell_id == cell_id)
        if status is not None:
            stmt = stmt.where(Discrepancy.status == status)
        if severity is not None:
            stmt = stmt.where(Discrepancy.severity == severity)
        if rule_code is not None:
            stmt = stmt.where(Discrepancy.rule_code == rule_code)
        stmt = stmt.order_by(Discrepancy.detected_at.desc()).limit(limit)
        return list(self._session.scalars(stmt).all())

    def get_latest_transition(self, cell_id: UUID) -> StateTransition | None:
        stmt = (
            select(StateTransition)
            .where(StateTransition.cell_id == cell_id)
            .order_by(StateTransition.occurred_at.desc())
            .limit(1)
        )
        return self._session.scalar(stmt)

    def get_recent_readings(self, cell_id: UUID, limit: int = 3) -> list[TelemetryReading]:
        stmt = (
            select(TelemetryReading)
            .where(TelemetryReading.cell_id == cell_id)
            .order_by(TelemetryReading.recorded_at.desc())
            .limit(limit)
        )
        return list(self._session.scalars(stmt).all())

    def get_latest_placement_event(
        self,
        booking_id: UUID,
        event_type: str | None = None,
    ) -> PlacementEvent | None:
        stmt = select(PlacementEvent).where(PlacementEvent.booking_id == booking_id)
        if event_type is not None:
            stmt = stmt.where(PlacementEvent.event_type == event_type)
        stmt = stmt.order_by(PlacementEvent.created_at.desc()).limit(1)
        return self._session.scalar(stmt)

    def list_adjacent_cells(self, rack_id: UUID, row_index: int, col_index: int) -> list[Cell]:
        manhattan = func.abs(Cell.row_index - row_index) + func.abs(Cell.col_index - col_index)
        stmt = (
            select(Cell)
            .where(Cell.rack_id == rack_id, manhattan == 1)
            .order_by(Cell.row_index, Cell.col_index)
        )
        return list(self._session.scalars(stmt).all())

    def list_relevant_bookings(self, rack_id: UUID | None = None) -> list[Booking]:
        statuses = (BookingStatus.ACTIVE.value, BookingStatus.CONFIRMED.value)
        stmt = (
            select(Booking)
            .options(selectinload(Booking.cell), selectinload(Booking.item))
            .where(Booking.status.in_(statuses))
        )
        if rack_id is not None:
            stmt = stmt.join(Cell, Cell.id == Booking.cell_id).where(Cell.rack_id == rack_id)
        stmt = stmt.order_by(Booking.start_time.asc())
        return list(self._session.scalars(stmt).all())

    def list_open_since(self, cell_id: UUID, since_dt: datetime, until_dt: datetime) -> list[Discrepancy]:
        stmt = select(Discrepancy).where(
            Discrepancy.cell_id == cell_id,
            Discrepancy.detected_at >= since_dt,
            Discrepancy.detected_at <= until_dt,
        )
        return list(self._session.scalars(stmt).all())
