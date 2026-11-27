import logging

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.exceptions import DatabaseOperationError
from app.models.telemetry import StateTransition, TelemetryReading
from app.repositories.base_repository import BaseRepository

logger = logging.getLogger("smartrack.telemetry_repo")

class TelemetryRepository(BaseRepository[TelemetryReading]):

    def __init__(self, session: Session) -> None:
        super().__init__(session, TelemetryReading)

    def insert_readings_idempotent(self, rows: list[dict]) -> tuple[int, int]:
        if not rows:
            return 0, 0
        try:
            stmt = (
                pg_insert(TelemetryReading)
                .values(rows)
                .on_conflict_do_nothing(constraint="uq_telemetry_cell_recorded_at")
                .returning(TelemetryReading.id)
            )
            inserted_ids = list(self._session.scalars(stmt).all())
            inserted_count = len(inserted_ids)
            return inserted_count, len(rows) - inserted_count
        except SQLAlchemyError as exc:
            self._session.rollback()
            logger.exception("Помилка пакетної вставки telemetry_readings: %s", exc)
            raise DatabaseOperationError() from exc

    def insert_transitions_idempotent(self, rows: list[dict]) -> tuple[int, int]:
        if not rows:
            return 0, 0
        try:
            stmt = (
                pg_insert(StateTransition)
                .values(rows)
                .on_conflict_do_nothing(constraint="uq_transition_cell_time_state")
                .returning(StateTransition.id)
            )
            inserted_ids = list(self._session.scalars(stmt).all())
            inserted_count = len(inserted_ids)
            return inserted_count, len(rows) - inserted_count
        except SQLAlchemyError as exc:
            self._session.rollback()
            logger.exception("Помилка пакетної вставки state_transitions: %s", exc)
            raise DatabaseOperationError() from exc
