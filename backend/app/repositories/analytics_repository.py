from datetime import date, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.analytics import UsageAggregate
from app.models.booking import Booking
from app.models.discrepancy import Discrepancy
from app.models.enums import BookingStatus
from app.models.telemetry import StateTransition, TelemetryReading
from app.repositories.base_repository import BaseRepository

class AnalyticsRepository(BaseRepository[UsageAggregate]):

    def __init__(self, session: Session) -> None:
        super().__init__(session, UsageAggregate)

    def get_last_transition_before(self, cell_id: UUID, before_dt: datetime) -> StateTransition | None:
        stmt = (
            select(StateTransition)
            .where(StateTransition.cell_id == cell_id, StateTransition.occurred_at < before_dt)
            .order_by(StateTransition.occurred_at.desc())
            .limit(1)
        )
        return self._session.scalar(stmt)

    def list_transitions_in_window(
        self,
        cell_id: UUID,
        start_dt: datetime,
        end_dt: datetime,
    ) -> list[StateTransition]:
        stmt = (
            select(StateTransition)
            .where(
                StateTransition.cell_id == cell_id,
                StateTransition.occurred_at >= start_dt,
                StateTransition.occurred_at < end_dt,
            )
            .order_by(StateTransition.occurred_at.asc())
        )
        return list(self._session.scalars(stmt).all())

    def list_readings_in_window(
        self,
        cell_id: UUID,
        start_dt: datetime,
        end_dt: datetime,
    ) -> list[TelemetryReading]:
        stmt = (
            select(TelemetryReading)
            .where(
                TelemetryReading.cell_id == cell_id,
                TelemetryReading.recorded_at >= start_dt,
                TelemetryReading.recorded_at < end_dt,
            )
            .order_by(TelemetryReading.recorded_at.asc())
        )
        return list(self._session.scalars(stmt).all())

    def list_bookings_in_window(
        self,
        cell_id: UUID,
        start_dt: datetime,
        end_dt: datetime,
    ) -> list[Booking]:
        valid_statuses = (
            BookingStatus.ACTIVE.value,
            BookingStatus.CONFIRMED.value,
            BookingStatus.COMPLETED.value,
            BookingStatus.EXPIRED.value,
        )
        stmt = (
            select(Booking)
            .where(
                Booking.cell_id == cell_id,
                Booking.status.in_(valid_statuses),
                Booking.start_time < end_dt,
                Booking.end_time > start_dt,
            )
            .order_by(Booking.start_time.asc())
        )
        return list(self._session.scalars(stmt).all())

    def count_discrepancies_in_window(
        self,
        cell_id: UUID,
        start_dt: datetime,
        end_dt: datetime,
    ) -> int:
        stmt = select(func.count(Discrepancy.id)).where(
            Discrepancy.cell_id == cell_id,
            Discrepancy.detected_at >= start_dt,
            Discrepancy.detected_at < end_dt,
        )
        return int(self._session.scalar(stmt) or 0)

    def upsert_aggregate(
        self,
        cell_id: UUID,
        period_date: date,
        period_hour: int | None,
        metrics: dict,
    ) -> UsageAggregate:
        stmt = select(UsageAggregate).where(
            UsageAggregate.cell_id == cell_id,
            UsageAggregate.period_date == period_date,
        )
        if period_hour is None:
            stmt = stmt.where(UsageAggregate.period_hour.is_(None))
        else:
            stmt = stmt.where(UsageAggregate.period_hour == period_hour)

        existing = self._session.scalar(stmt)
        if existing is not None:
            existing.occupancy_rate_pct = metrics["occupancy_rate_pct"]
            existing.idle_booking_ratio_pct = metrics["idle_booking_ratio_pct"]
            existing.space_utilization_pct = metrics["space_utilization_pct"]
            existing.turnover_count = metrics["turnover_count"]
            existing.avg_duration_sec = metrics["avg_duration_sec"]
            existing.discrepancy_count = metrics["discrepancy_count"]
            return existing

        record = UsageAggregate(
            cell_id=cell_id,
            period_date=period_date,
            period_hour=period_hour,
            occupancy_rate_pct=metrics["occupancy_rate_pct"],
            idle_booking_ratio_pct=metrics["idle_booking_ratio_pct"],
            space_utilization_pct=metrics["space_utilization_pct"],
            turnover_count=metrics["turnover_count"],
            avg_duration_sec=metrics["avg_duration_sec"],
            discrepancy_count=metrics["discrepancy_count"],
        )
        self._session.add(record)
        self._session.flush()
        return record
