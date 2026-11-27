from datetime import datetime, timezone
import uuid

from sqlalchemy import Boolean, DateTime, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.constants import DEFAULT_LOCALE, DEFAULT_TIMEZONE, DEFAULT_UNIT_SYSTEM
from app.db.base import Base
from app.models.enums import UserRole

class User(Base):

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    public_label: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False, default=UserRole.MEMBER.value)
    preferred_locale: Mapped[str] = mapped_column(String(8), nullable=False, default=DEFAULT_LOCALE)
    unit_system: Mapped[str] = mapped_column(String(16), nullable=False, default=DEFAULT_UNIT_SYSTEM)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default=DEFAULT_TIMEZONE)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_anonymized: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    gdpr_consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    bookings = relationship("Booking", back_populates="user")
