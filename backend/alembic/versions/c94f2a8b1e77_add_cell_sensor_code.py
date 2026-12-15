from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "c94f2a8b1e77"
down_revision: Union[str, Sequence[str], None] = "b7e3c91a2d44"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

def upgrade() -> None:
    op.add_column("cells", sa.Column("sensor_code", sa.String(length=16), nullable=True))
    op.execute("UPDATE cells SET sensor_code = cell_code WHERE sensor_code IS NULL")
    op.alter_column("cells", "sensor_code", nullable=False)
    op.create_unique_constraint("uq_cells_rack_sensor_code", "cells", ["rack_id", "sensor_code"])

def downgrade() -> None:
    op.drop_constraint("uq_cells_rack_sensor_code", "cells", type_="unique")
    op.drop_column("cells", "sensor_code")
