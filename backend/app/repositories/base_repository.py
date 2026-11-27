import logging
from typing import Generic, TypeVar
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.constants import DEFAULT_PAGE_LIMIT
from app.core.exceptions import DatabaseOperationError, DuplicateEntityError
from app.db.base import Base

ModelT = TypeVar("ModelT", bound=Base)
logger = logging.getLogger("smartrack.repository")

class BaseRepository(Generic[ModelT]):

    def __init__(self, session: Session, model_cls: type[ModelT]) -> None:
        self._session = session
        self._model_cls = model_cls

    def get_by_id(self, entity_id: UUID | str) -> ModelT | None:
        try:
            return self._session.get(self._model_cls, entity_id)
        except SQLAlchemyError as exc:
            logger.exception("Помилка читання сутності %s за ID: %s", self._model_cls.__name__, exc)
            raise DatabaseOperationError() from exc

    def list_paginated(self, offset: int = 0, limit: int = DEFAULT_PAGE_LIMIT) -> list[ModelT]:
        try:
            stmt = select(self._model_cls).offset(offset).limit(limit)
            return list(self._session.scalars(stmt).all())
        except SQLAlchemyError as exc:
            logger.exception("Помилка пагінованого читання %s: %s", self._model_cls.__name__, exc)
            raise DatabaseOperationError() from exc

    def add_and_commit(self, entity: ModelT) -> ModelT:
        try:
            self._session.add(entity)
            self._session.commit()
            self._session.refresh(entity)
            return entity
        except IntegrityError as exc:
            self._session.rollback()
            logger.warning("Конфлікт цілісності у %s: %s", self._model_cls.__name__, exc)
            raise DuplicateEntityError() from exc
        except SQLAlchemyError as exc:
            self._session.rollback()
            logger.exception("Помилка збереження у %s: %s", self._model_cls.__name__, exc)
            raise DatabaseOperationError() from exc

    def commit_changes(self, entity: ModelT | None = None) -> ModelT | None:
        try:
            self._session.commit()
            if entity is not None:
                self._session.refresh(entity)
            return entity
        except IntegrityError as exc:
            self._session.rollback()
            logger.warning("Конфлікт цілісності при коміті %s: %s", self._model_cls.__name__, exc)
            raise DuplicateEntityError() from exc
        except SQLAlchemyError as exc:
            self._session.rollback()
            logger.exception("Помилка фіксації змін %s: %s", self._model_cls.__name__, exc)
            raise DatabaseOperationError() from exc

    def delete_and_commit(self, entity: ModelT) -> None:
        try:
            self._session.delete(entity)
            self._session.commit()
        except SQLAlchemyError as exc:
            self._session.rollback()
            logger.exception("Помилка видалення з %s: %s", self._model_cls.__name__, exc)
            raise DatabaseOperationError() from exc
