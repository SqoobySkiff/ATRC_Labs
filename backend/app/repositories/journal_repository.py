from datetime import date
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.administration import AuditLog, SystemSetting
from app.models.analytics import UsageAggregate
from app.models.discrepancy import Discrepancy
from app.models.telemetry import StateTransition
from app.repositories.base_repository import BaseRepository

class JournalRepository:

    def __init__(self, session: Session) -> None:
        self._session = session

    def list_transitions(self, cell_id: UUID | None = None, limit: int = 100) -> list[StateTransition]:
        stmt = select(StateTransition)
        if cell_id is not None:
            stmt = stmt.where(StateTransition.cell_id == cell_id)
        stmt = stmt.order_by(StateTransition.occurred_at.desc()).limit(limit)
        return list(self._session.scalars(stmt).all())

    def list_usage_aggregates(
        self,
        cell_id: UUID | None = None,
        period_date: date | None = None,
        limit: int = 100,
    ) -> list[UsageAggregate]:
        stmt = select(UsageAggregate)
        if cell_id is not None:
            stmt = stmt.where(UsageAggregate.cell_id == cell_id)
        if period_date is not None:
            stmt = stmt.where(UsageAggregate.period_date == period_date)
        stmt = stmt.order_by(UsageAggregate.period_date.desc(), UsageAggregate.period_hour.desc()).limit(limit)
        return list(self._session.scalars(stmt).all())

    def list_discrepancies(
        self,
        cell_id: UUID | None = None,
        status: str | None = None,
        limit: int = 100,
    ) -> list[Discrepancy]:
        stmt = select(Discrepancy)
        if cell_id is not None:
            stmt = stmt.where(Discrepancy.cell_id == cell_id)
        if status is not None:
            stmt = stmt.where(Discrepancy.status == status)
        stmt = stmt.order_by(Discrepancy.detected_at.desc()).limit(limit)
        return list(self._session.scalars(stmt).all())

class SettingsRepository(BaseRepository[SystemSetting]):

    def __init__(self, session: Session) -> None:
        super().__init__(session, SystemSetting)

    def get_by_key(self, key: str) -> SystemSetting | None:
        return self._session.get(SystemSetting, key)

    def list_all_settings(self) -> list[SystemSetting]:
        stmt = select(SystemSetting).order_by(SystemSetting.category, SystemSetting.key)
        return list(self._session.scalars(stmt).all())

    def record_audit_event(
        self,
        action_type: str,
        target_entity: str,
        actor_user_id: UUID | None = None,
        details_json: dict | None = None,
    ) -> AuditLog:
        entry = AuditLog(
            actor_user_id=actor_user_id,
            action_type=action_type,
            target_entity=target_entity,
            details_json=details_json,
        )
        self._session.add(entry)
        return entry
