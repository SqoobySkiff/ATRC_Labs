from datetime import datetime, timedelta, timezone
import pytest
from sqlalchemy.orm import Session

from app.core.exceptions import DuplicateEntityError
from app.core.security import PasswordHasher
from app.models.enums import CellPhysicalState
from app.models.user import User
from app.repositories.rack_repository import CellRepository, ItemRepository, RackRepository
from app.repositories.telemetry_repository import TelemetryRepository
from app.repositories.user_repository import UserRepository

def test_user_repository_duplicate_email_triggers_rollback(db_session: Session) -> None:
    repo = UserRepository(db_session)
    duplicate = User(
        email="vadym.karban@nure.ua",
        full_name="Дублікат",
        public_label="USR-9999",
        password_hash=PasswordHasher.hash_password("Password123!"),
    )
    with pytest.raises(DuplicateEntityError):
        repo.add_and_commit(duplicate)

    existing = repo.get_by_email("vadym.karban@nure.ua")
    assert existing is not None
    assert existing.public_label == "USR-2402"

def test_rack_and_cell_repository_queries(db_session: Session) -> None:
    rack_repo = RackRepository(db_session)
    rack = rack_repo.get_by_code("rack-lab-01")
    assert rack is not None
    loaded = rack_repo.get_with_cells(rack.id)
    assert loaded is not None
    assert len(loaded.cells) == 4
    assert [c.cell_code for c in loaded.cells] == ["A1", "A2", "A3", "A4"]
    assert loaded.cells[0].build_qr_uri(rack.code).startswith("smartrack://v1/rack/rack-lab-01/cell/A1?token=")

def test_telemetry_repository_batch_deduplication(db_session: Session) -> None:
    rack = RackRepository(db_session).get_by_code("rack-lab-01")
    assert rack is not None
    cell = CellRepository(db_session).get_by_rack_and_code(rack.id, "A2")
    assert cell is not None

    t0 = datetime.now(timezone.utc) - timedelta(minutes=2)
    repo = TelemetryRepository(db_session)
    readings = [
        {
            "cell_id": cell.id,
            "ingestion_mode": "BATCH",
            "distance_mm": 135,
            "baseline_mm": 300,
            "estimated_height_mm": 165,
            "is_present": True,
            "sigma_mm": 1.0,
            "signal_quality": 0.99,
            "recorded_at": t0,
        }
    ]
    transitions = [
        {
            "cell_id": cell.id,
            "matched_booking_id": None,
            "from_state": CellPhysicalState.EMPTY.value,
            "to_state": CellPhysicalState.OCCUPIED.value,
            "prev_distance_mm": 299,
            "new_distance_mm": 135,
            "derived_height_mm": 165,
            "stabilization_ms": 3000,
            "occurred_at": t0,
        }
    ]

    ins_r1, dup_r1 = repo.insert_readings_idempotent(readings)
    ins_t1, dup_t1 = repo.insert_transitions_idempotent(transitions)
    repo.commit_changes()
    assert (ins_r1, dup_r1) == (1, 0)
    assert (ins_t1, dup_t1) == (1, 0)

    ins_r2, dup_r2 = repo.insert_readings_idempotent(readings)
    ins_t2, dup_t2 = repo.insert_transitions_idempotent(transitions)
    repo.commit_changes()
    assert (ins_r2, dup_r2) == (0, 1)
    assert (ins_t2, dup_t2) == (0, 1)

def test_item_repository_active_lookup(db_session: Session) -> None:
    repo = ItemRepository(db_session)
    osc = repo.get_by_sku("OSC-FNIRSI-01")
    assert osc is not None
    assert osc.expected_height_mm == 155
