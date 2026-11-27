from collections.abc import Generator
import logging

from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.core.exceptions import DatabaseOperationError

logger = logging.getLogger("smartrack.db")

class DatabaseSessionManager:

    def __init__(self, database_url: str) -> None:
        self.engine = create_engine(
            database_url,
            pool_pre_ping=True,
            pool_size=10,
            max_overflow=20,
            future=True,
        )
        self.session_factory = sessionmaker(
            bind=self.engine,
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
            class_=Session,
        )

    def open_session(self) -> Generator[Session, None, None]:
        session = self.session_factory()
        try:
            yield session
        except SQLAlchemyError as exc:
            session.rollback()
            logger.exception("Помилка SQLAlchemy у межах сесії БД: %s", exc)
            raise DatabaseOperationError() from exc
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

session_manager = DatabaseSessionManager(settings.database_url)

def get_db_session() -> Generator[Session, None, None]:
    yield from session_manager.open_session()
