from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.user import User
from app.repositories.base_repository import BaseRepository

class UserRepository(BaseRepository[User]):

    def __init__(self, session: Session) -> None:
        super().__init__(session, User)

    def get_by_email(self, email: str) -> User | None:
        stmt = select(User).where(User.email == email.strip().lower())
        return self._session.scalar(stmt)

    def get_by_public_label(self, label: str) -> User | None:
        stmt = select(User).where(User.public_label == label.strip())
        return self._session.scalar(stmt)
