from datetime import datetime, timezone
import uuid

from sqlalchemy import DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.constants import (
    DEFAULT_BASELINE_MM,
    DEFAULT_DEBOUNCE_MS,
    DEFAULT_HYSTERESIS_MM,
    DEFAULT_THRESHOLD_DELTA_MM,
    QR_URI_PREFIX,
)
from app.db.base import Base
from app.models.enums import CellLogicalStatus, CellPhysicalState

class Cell(Base):

    __tablename__ = "cells"
    __table_args__ = (
        UniqueConstraint("rack_id", "cell_code", name="uq_cells_rack_code"),
        UniqueConstraint("rack_id", "row_index", "col_index", name="uq_cells_rack_position"),
        UniqueConstraint("rack_id", "sensor_code", name="uq_cells_rack_sensor_code"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    rack_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("racks.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    cell_code: Mapped[str] = mapped_column(String(16), nullable=False)
    sensor_code: Mapped[str] = mapped_column(String(16), nullable=False)
    row_index: Mapped[int] = mapped_column(Integer, nullable=False)
    col_index: Mapped[int] = mapped_column(Integer, nullable=False)
    qr_token: Mapped[str] = mapped_column(String(96), unique=True, nullable=False, index=True)
    max_height_mm: Mapped[int] = mapped_column(Integer, nullable=False, default=DEFAULT_BASELINE_MM)
    baseline_mm: Mapped[int] = mapped_column(Integer, nullable=False, default=DEFAULT_BASELINE_MM)
    threshold_delta_mm: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=DEFAULT_THRESHOLD_DELTA_MM,
    )
    hysteresis_mm: Mapped[int] = mapped_column(Integer, nullable=False, default=DEFAULT_HYSTERESIS_MM)
    debounce_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=DEFAULT_DEBOUNCE_MS)
    last_distance_mm: Mapped[int | None] = mapped_column(Integer, nullable=True)
    physical_state: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=CellPhysicalState.EMPTY.value,
    )
    logical_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=CellLogicalStatus.FREE.value,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    rack = relationship("Rack", back_populates="cells")
    bookings = relationship("Booking", back_populates="cell")
    calibration_logs = relationship(
        "CalibrationLog",
        back_populates="cell",
        cascade="all, delete-orphan",
    )

    def build_qr_uri(self, rack_code: str) -> str:
        return f"{QR_URI_PREFIX}/rack/{rack_code}/cell/{self.cell_code}?token={self.qr_token}"
