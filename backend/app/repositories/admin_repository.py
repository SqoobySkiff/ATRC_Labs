from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models import (
    AuditLog,
    Booking,
    CalibrationLog,
    Cell,
    Discrepancy,
    Item,
    ManagedCertificate,
    PlacementEvent,
    Rack,
    StateTransition,
    SystemSetting,
    TelemetryReading,
    UsageAggregate,
    User,
)
from app.models.enums import UserRole
from app.repositories.base_repository import BaseRepository

class AdminRepository:

    def __init__(self, session: Session) -> None:
        self._session = session

    def count_active_admins(self) -> int:
        stmt = select(func.count(User.id)).where(
            User.role == UserRole.ADMIN.value,
            User.is_active.is_(True),
            User.is_anonymized.is_(False),
        )
        return int(self._session.scalar(stmt) or 0)

    def list_audit_logs(
        self,
        action_type: str | None = None,
        actor_user_id: UUID | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
        limit: int = 100,
    ) -> list[AuditLog]:
        stmt = select(AuditLog)
        if action_type is not None:
            stmt = stmt.where(AuditLog.action_type == action_type)
        if actor_user_id is not None:
            stmt = stmt.where(AuditLog.actor_user_id == actor_user_id)
        if since is not None:
            stmt = stmt.where(AuditLog.created_at >= since)
        if until is not None:
            stmt = stmt.where(AuditLog.created_at <= until)
        stmt = stmt.order_by(AuditLog.created_at.desc()).limit(limit)
        return list(self._session.scalars(stmt).all())

    def get_table_row_counts(self) -> dict[str, int]:
        models = (
            ("users", User),
            ("racks", Rack),
            ("cells", Cell),
            ("items", Item),
            ("bookings", Booking),
            ("placement_events", PlacementEvent),
            ("telemetry_readings", TelemetryReading),
            ("state_transitions", StateTransition),
            ("usage_aggregates", UsageAggregate),
            ("discrepancies", Discrepancy),
            ("calibration_logs", CalibrationLog),
            ("system_settings", SystemSetting),
            ("audit_logs", AuditLog),
            ("certificates", ManagedCertificate),
        )
        counts: dict[str, int] = {}
        for name, model_cls in models:
            counts[name] = int(self._session.scalar(select(func.count()).select_from(model_cls)) or 0)
        return counts

    def purge_telemetry_before(self, cutoff_dt: datetime, dry_run: bool) -> int:
        count_stmt = select(func.count(TelemetryReading.id)).where(
            TelemetryReading.recorded_at < cutoff_dt
        )
        matched = int(self._session.scalar(count_stmt) or 0)
        if not dry_run and matched > 0:
            self._session.execute(
                delete(TelemetryReading).where(TelemetryReading.recorded_at < cutoff_dt)
            )
        return matched

    def purge_archives_before(self, cutoff_dt: datetime, dry_run: bool) -> tuple[int, int]:
        tr_count = int(
            self._session.scalar(
                select(func.count(StateTransition.id)).where(StateTransition.occurred_at < cutoff_dt)
            )
            or 0
        )
        pe_count = int(
            self._session.scalar(
                select(func.count(PlacementEvent.id)).where(PlacementEvent.created_at < cutoff_dt)
            )
            or 0
        )
        if not dry_run:
            if tr_count > 0:
                self._session.execute(
                    delete(StateTransition).where(StateTransition.occurred_at < cutoff_dt)
                )
            if pe_count > 0:
                self._session.execute(
                    delete(PlacementEvent).where(PlacementEvent.created_at < cutoff_dt)
                )
        return tr_count, pe_count

class CertificateRepository(BaseRepository[ManagedCertificate]):

    def __init__(self, session: Session) -> None:
        super().__init__(session, ManagedCertificate)

    def list_all_ordered(self) -> list[ManagedCertificate]:
        stmt = select(ManagedCertificate).order_by(ManagedCertificate.created_at.desc())
        return list(self._session.scalars(stmt).all())
