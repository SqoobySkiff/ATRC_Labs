from datetime import datetime, timezone
import uuid

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

class TelemetryReading(Base):

    __tablename__ = "telemetry_readings"
    __table_args__ = (UniqueConstraint("cell_id", "recorded_at", name="uq_telemetry_cell_recorded_at"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    cell_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cells.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    ingestion_mode: Mapped[str] = mapped_column(String(16), nullable=False)
    distance_mm: Mapped[int] = mapped_column(Integer, nullable=False)
    baseline_mm: Mapped[int] = mapped_column(Integer, nullable=False)
    estimated_height_mm: Mapped[int] = mapped_column(Integer, nullable=False)
    is_present: Mapped[bool] = mapped_column(Boolean, nullable=False)
    sigma_mm: Mapped[float | None] = mapped_column(Float, nullable=True)
    signal_quality: Mapped[float | None] = mapped_column(Float, nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

class StateTransition(Base):

    __tablename__ = "state_transitions"
    __table_args__ = (
        UniqueConstraint("cell_id", "occurred_at", "to_state", name="uq_transition_cell_time_state"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    cell_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cells.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    matched_booking_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("bookings.id", ondelete="SET NULL"),
        nullable=True,
    )
    from_state: Mapped[str] = mapped_column(String(32), nullable=False)
    to_state: Mapped[str] = mapped_column(String(32), nullable=False)
    prev_distance_mm: Mapped[int] = mapped_column(Integer, nullable=False)
    new_distance_mm: Mapped[int] = mapped_column(Integer, nullable=False)
    derived_height_mm: Mapped[int] = mapped_column(Integer, nullable=False)
    stabilization_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
