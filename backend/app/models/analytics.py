from datetime import date
import uuid

from sqlalchemy import Date, Float, ForeignKey, Integer, SmallInteger, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

class UsageAggregate(Base):

    __tablename__ = "usage_aggregates"
    __table_args__ = (
        UniqueConstraint("cell_id", "period_date", "period_hour", name="uq_usage_cell_period"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    cell_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cells.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    period_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    period_hour: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    occupancy_rate_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    idle_booking_ratio_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    space_utilization_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    turnover_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    avg_duration_sec: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    discrepancy_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
