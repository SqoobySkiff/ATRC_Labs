from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.booking import Booking, PlacementEvent
from app.models.enums import BookingStatus
from app.repositories.base_repository import BaseRepository

class BookingRepository(BaseRepository[Booking]):

    def __init__(self, session: Session) -> None:
        super().__init__(session, Booking)

    def get_detailed(self, booking_id: UUID) -> Booking | None:
        stmt = (
            select(Booking)
            .options(
                selectinload(Booking.cell),
                selectinload(Booking.item),
                selectinload(Booking.placement_events),
            )
            .where(Booking.id == booking_id)
        )
        return self._session.scalar(stmt)

    def list_filtered(
        self,
        cell_id: UUID | None = None,
        status: str | None = None,
        user_id: UUID | None = None,
        limit: int = 100,
    ) -> list[Booking]:
        stmt = select(Booking).options(selectinload(Booking.cell), selectinload(Booking.item))
        if cell_id is not None:
            stmt = stmt.where(Booking.cell_id == cell_id)
        if status is not None:
            stmt = stmt.where(Booking.status == status)
        if user_id is not None:
            stmt = stmt.where(Booking.user_id == user_id)
        stmt = stmt.order_by(Booking.start_time.desc()).limit(limit)
        return list(self._session.scalars(stmt).all())

    def find_overlapping_bookings(
        self,
        cell_id: UUID,
        start_time: datetime,
        end_time: datetime,
    ) -> list[Booking]:
        active_statuses = (BookingStatus.ACTIVE.value, BookingStatus.CONFIRMED.value)
        stmt = select(Booking).where(
            Booking.cell_id == cell_id,
            Booking.status.in_(active_statuses),
            Booking.start_time < end_time,
            Booking.end_time > start_time,
        )
        return list(self._session.scalars(stmt).all())

    def get_active_booking_for_cell(self, cell_id: UUID, at_time: datetime) -> Booking | None:
        active_statuses = (BookingStatus.ACTIVE.value, BookingStatus.CONFIRMED.value)
        stmt = (
            select(Booking)
            .options(selectinload(Booking.item))
            .where(
                Booking.cell_id == cell_id,
                Booking.status.in_(active_statuses),
                Booking.start_time <= at_time,
                Booking.end_time >= at_time,
            )
            .order_by(Booking.start_time.asc())
        )
        return self._session.scalar(stmt)

    def add_placement_event(self, event: PlacementEvent) -> PlacementEvent:
        self._session.add(event)
        return event
