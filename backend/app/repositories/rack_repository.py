from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.administration import CalibrationLog
from app.models.cell import Cell
from app.models.item import Item
from app.models.rack import Rack
from app.repositories.base_repository import BaseRepository

class RackRepository(BaseRepository[Rack]):

    def __init__(self, session: Session) -> None:
        super().__init__(session, Rack)

    def get_by_code(self, code: str) -> Rack | None:
        stmt = select(Rack).where(Rack.code == code.strip())
        return self._session.scalar(stmt)

    def get_with_cells(self, rack_id: UUID) -> Rack | None:
        stmt = select(Rack).options(selectinload(Rack.cells)).where(Rack.id == rack_id)
        return self._session.scalar(stmt)

    def list_all_racks(self) -> list[Rack]:
        stmt = select(Rack).order_by(Rack.code)
        return list(self._session.scalars(stmt).all())

class CellRepository(BaseRepository[Cell]):

    def __init__(self, session: Session) -> None:
        super().__init__(session, Cell)

    def get_by_qr_token(self, qr_token: str) -> Cell | None:
        stmt = select(Cell).options(selectinload(Cell.rack)).where(Cell.qr_token == qr_token.strip())
        return self._session.scalar(stmt)

    def get_by_rack_and_code(self, rack_id: UUID, cell_code: str) -> Cell | None:
        stmt = select(Cell).where(Cell.rack_id == rack_id, Cell.cell_code == cell_code.strip())
        return self._session.scalar(stmt)

    def get_by_rack_and_sensor_code(self, rack_id: UUID, sensor_code: str) -> Cell | None:
        stmt = select(Cell).where(Cell.rack_id == rack_id, Cell.sensor_code == sensor_code.strip())
        return self._session.scalar(stmt)

    def list_by_rack(self, rack_id: UUID) -> list[Cell]:
        stmt = (
            select(Cell)
            .where(Cell.rack_id == rack_id)
            .order_by(Cell.row_index, Cell.col_index)
        )
        return list(self._session.scalars(stmt).all())

    def list_calibration_logs(self, cell_id: UUID, limit: int = 50) -> list[CalibrationLog]:
        stmt = (
            select(CalibrationLog)
            .where(CalibrationLog.cell_id == cell_id)
            .order_by(CalibrationLog.calibrated_at.desc())
            .limit(limit)
        )
        return list(self._session.scalars(stmt).all())

class ItemRepository(BaseRepository[Item]):

    def __init__(self, session: Session) -> None:
        super().__init__(session, Item)

    def get_by_sku(self, sku: str) -> Item | None:
        stmt = select(Item).where(Item.sku == sku.strip())
        return self._session.scalar(stmt)

    def list_active(self, include_inactive: bool = False) -> list[Item]:
        stmt = select(Item)
        if not include_inactive:
            stmt = stmt.where(Item.is_active.is_(True))
        return list(self._session.scalars(stmt).all())
