from datetime import date, datetime, time, timedelta, timezone
import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.seed import DEMO_RACK_DEVICE_TOKEN
from app.models.booking import Booking, PlacementEvent
from app.models.cell import Cell
from app.models.enums import (
    BookingStatus,
    CellLogicalStatus,
    CellPhysicalState,
    DiscrepancyRuleCode,
    IngestionMode,
    PlacementEventType,
    SourceChannel,
)
from app.models.item import Item
from app.models.rack import Rack
from app.models.telemetry import StateTransition, TelemetryReading
from app.models.user import User
from app.services.diagnostic_service import DiagnosticService, GeminiDiagnosticClient

def _auth_headers(client: TestClient, email: str, password: str) -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}

def test_discrepancy_rules_evaluate_and_one_click_neighbor_swap(
    client: TestClient,
    db_session: Session,
) -> None:
    admin_hdr = _auth_headers(client, "admin@nure.ua", "AdminPass123!")
    now_utc = datetime.now(timezone.utc)

    rack = db_session.scalar(select(Rack).where(Rack.code == "rack-lab-01"))
    assert rack is not None
    cells = {c.cell_code: c for c in db_session.scalars(select(Cell).where(Cell.rack_id == rack.id)).all()}
    item_osc = db_session.scalar(select(Item).where(Item.sku == "OSC-FNIRSI-01"))
    item_mm = db_session.scalar(select(Item).where(Item.sku == "MM-UNIT-02"))
    student = db_session.scalar(select(User).where(User.email == "vadym.karban@nure.ua"))
    assert item_osc and item_mm and student

    cell_a1 = cells["A1"]
    booking_a1 = Booking(
        cell_id=cell_a1.id,
        item_id=item_osc.id,
        user_id=student.id,
        booked_by_label=student.public_label,
        start_time=now_utc - timedelta(hours=1),
        end_time=now_utc + timedelta(hours=2),
        status=BookingStatus.CONFIRMED.value,
    )
    db_session.add(booking_a1)
    cell_a1.physical_state = CellPhysicalState.OCCUPIED.value
    cell_a1.logical_status = CellLogicalStatus.CONFIRMED_OCCUPIED.value
    cell_a1.last_distance_mm = 250

    cell_a2 = cells["A2"]
    cell_a3 = cells["A3"]
    booking_a2 = Booking(
        cell_id=cell_a2.id,
        item_id=item_osc.id,
        user_id=student.id,
        booked_by_label=student.public_label,
        start_time=now_utc - timedelta(seconds=25),
        end_time=now_utc + timedelta(hours=2),
        status=BookingStatus.ACTIVE.value,
    )
    db_session.add(booking_a2)
    cell_a2.physical_state = CellPhysicalState.EMPTY.value
    cell_a2.logical_status = CellLogicalStatus.RESERVED_AWAITING.value

    cell_a3.physical_state = CellPhysicalState.OCCUPIED.value
    cell_a3.logical_status = CellLogicalStatus.FREE.value
    cell_a3.last_distance_mm = 145
    db_session.add(
        StateTransition(
            cell_id=cell_a3.id,
            from_state=CellPhysicalState.EMPTY.value,
            to_state=CellPhysicalState.OCCUPIED.value,
            prev_distance_mm=300,
            new_distance_mm=145,
            derived_height_mm=155,
            stabilization_ms=3000,
            occurred_at=now_utc - timedelta(seconds=10),
        )
    )

    cell_a4 = cells["A4"]
    booking_a4 = Booking(
        cell_id=cell_a4.id,
        item_id=item_mm.id,
        user_id=student.id,
        booked_by_label=student.public_label,
        start_time=now_utc - timedelta(minutes=25),
        end_time=now_utc + timedelta(hours=1),
        status=BookingStatus.ACTIVE.value,
    )
    db_session.add(booking_a4)
    cell_a4.physical_state = CellPhysicalState.EMPTY.value
    cell_a4.logical_status = CellLogicalStatus.RESERVED_AWAITING.value

    db_session.commit()

    eval_resp = client.post(
        "/api/v1/discrepancies/evaluate",
        json={"rack_id": str(rack.id)},
        headers=admin_hdr,
    )
    assert eval_resp.status_code == 200
    body = eval_resp.json()
    assert body["evaluated_cells"] == 4
    created_rules = {d["rule_code"]: d for d in body["created"]}

    assert DiscrepancyRuleCode.DISC_03_NEIGHBOR_SWAP.value in created_rules
    assert DiscrepancyRuleCode.DISC_05_NO_SHOW.value in created_rules
    assert DiscrepancyRuleCode.DISC_06_DIMENSION_MISMATCH.value in created_rules

    swap_disc = created_rules[DiscrepancyRuleCode.DISC_03_NEIGHBOR_SWAP.value]
    assert swap_disc["llm_confidence"] is not None
    assert swap_disc["llm_confidence"] >= 0.76
    assert swap_disc["llm_suggested_fix"]["action"] == "REASSIGN_BOOKING"
    assert swap_disc["llm_suggested_fix"]["to_cell_code"] == "A3"
    assert "email" not in str(swap_disc["context_snapshot"]).lower()

    eval_again = client.post(
        "/api/v1/discrepancies/evaluate",
        json={"rack_id": str(rack.id)},
        headers=admin_hdr,
    )
    assert eval_again.status_code == 200
    assert eval_again.json()["created_count"] == 0
    assert eval_again.json()["updated_count"] >= 3

    rediag_resp = client.post(
        f"/api/v1/discrepancies/{swap_disc['id']}/diagnose",
        headers=admin_hdr,
    )
    assert rediag_resp.status_code == 200
    assert rediag_resp.json()["provider"] in (
        "deterministic_fallback",
        f"gemini:{settings.gemini_model}",
        f"gemini:{settings.gemini_fallback_model}",
    )

    resolve_resp = client.post(
        f"/api/v1/discrepancies/{swap_disc['id']}/resolve",
        json={
            "status": "RESOLVED",
            "apply_suggested_fix": True,
            "resolution_note": "Автоматичне перепризначення на сусідню комірку A3",
        },
        headers=admin_hdr,
    )
    assert resolve_resp.status_code == 200
    res_data = resolve_resp.json()
    assert res_data["discrepancy"]["status"] == "RESOLVED"
    assert res_data["applied_action"] == "REASSIGN_BOOKING:A2->A3"

    db_session.expire_all()
    reloaded_booking = db_session.get(Booking, booking_a2.id)
    assert reloaded_booking is not None
    assert reloaded_booking.cell_id == cell_a3.id
    assert db_session.get(Cell, cell_a2.id).logical_status == CellLogicalStatus.FREE.value
    assert db_session.get(Cell, cell_a3.id).logical_status == CellLogicalStatus.RESERVED_AWAITING.value

def test_discrepancy_rules_confirmed_empty_premature_unbooked_overstay(
    client: TestClient,
    db_session: Session,
) -> None:
    admin_hdr = _auth_headers(client, "admin@nure.ua", "AdminPass123!")
    now_utc = datetime.now(timezone.utc)

    rack = db_session.scalar(select(Rack).where(Rack.code == "rack-lab-01"))
    assert rack is not None
    cells = {c.cell_code: c for c in db_session.scalars(select(Cell).where(Cell.rack_id == rack.id)).all()}
    item_mm = db_session.scalar(select(Item).where(Item.sku == "MM-UNIT-02"))
    student = db_session.scalar(select(User).where(User.email == "vadym.karban@nure.ua"))
    assert item_mm and student

    cell_a1 = cells["A1"]
    b_fictitious = Booking(
        cell_id=cell_a1.id,
        item_id=item_mm.id,
        user_id=student.id,
        booked_by_label=student.public_label,
        start_time=now_utc - timedelta(minutes=10),
        end_time=now_utc + timedelta(hours=1),
        status=BookingStatus.CONFIRMED.value,
    )
    db_session.add(b_fictitious)
    db_session.flush()
    db_session.add(
        PlacementEvent(
            booking_id=b_fictitious.id,
            cell_id=cell_a1.id,
            actor_user_id=student.id,
            event_type=PlacementEventType.PLACEMENT_CONFIRMED.value,
            source_channel=SourceChannel.ANDROID_QR.value,
            measured_distance_mm=300,
            sensor_verified=False,
            created_at=now_utc - timedelta(seconds=120),
        )
    )
    cell_a1.physical_state = CellPhysicalState.EMPTY.value
    cell_a1.logical_status = CellLogicalStatus.CONFIRMED_OCCUPIED.value

    cell_a2 = cells["A2"]
    b_premature = Booking(
        cell_id=cell_a2.id,
        item_id=item_mm.id,
        user_id=student.id,
        booked_by_label=student.public_label,
        start_time=now_utc - timedelta(minutes=20),
        end_time=now_utc + timedelta(hours=1),
        status=BookingStatus.CONFIRMED.value,
    )
    db_session.add(b_premature)
    db_session.flush()
    db_session.add(
        PlacementEvent(
            booking_id=b_premature.id,
            cell_id=cell_a2.id,
            actor_user_id=student.id,
            event_type=PlacementEventType.PLACEMENT_CONFIRMED.value,
            source_channel=SourceChannel.ANDROID_QR.value,
            measured_distance_mm=235,
            sensor_verified=True,
            created_at=now_utc - timedelta(minutes=15),
        )
    )
    db_session.add(
        StateTransition(
            cell_id=cell_a2.id,
            matched_booking_id=b_premature.id,
            from_state=CellPhysicalState.OCCUPIED.value,
            to_state=CellPhysicalState.EMPTY.value,
            prev_distance_mm=235,
            new_distance_mm=300,
            derived_height_mm=0,
            stabilization_ms=3000,
            occurred_at=now_utc - timedelta(minutes=2),
        )
    )
    cell_a2.physical_state = CellPhysicalState.EMPTY.value
    cell_a2.logical_status = CellLogicalStatus.CONFIRMED_OCCUPIED.value

    cell_a3 = cells["A3"]
    cell_a3.physical_state = CellPhysicalState.OCCUPIED.value
    cell_a3.logical_status = CellLogicalStatus.FREE.value
    cell_a3.last_distance_mm = 180
    db_session.add(
        StateTransition(
            cell_id=cell_a3.id,
            from_state=CellPhysicalState.EMPTY.value,
            to_state=CellPhysicalState.OCCUPIED.value,
            prev_distance_mm=300,
            new_distance_mm=180,
            derived_height_mm=120,
            stabilization_ms=3000,
            occurred_at=now_utc - timedelta(seconds=180),
        )
    )

    cell_a4 = cells["A4"]
    b_overstay = Booking(
        cell_id=cell_a4.id,
        item_id=item_mm.id,
        user_id=student.id,
        booked_by_label=student.public_label,
        start_time=now_utc - timedelta(hours=3),
        end_time=now_utc - timedelta(minutes=15),
        status=BookingStatus.CONFIRMED.value,
    )
    db_session.add(b_overstay)
    cell_a4.physical_state = CellPhysicalState.OCCUPIED.value
    cell_a4.logical_status = CellLogicalStatus.CONFIRMED_OCCUPIED.value
    cell_a4.last_distance_mm = 235

    db_session.commit()

    eval_resp = client.post(
        "/api/v1/discrepancies/evaluate",
        json={"rack_id": str(rack.id)},
        headers=admin_hdr,
    )
    assert eval_resp.status_code == 200
    rules = {d["rule_code"] for d in eval_resp.json()["created"]}
    assert DiscrepancyRuleCode.DISC_01_CONFIRMED_EMPTY.value in rules
    assert DiscrepancyRuleCode.DISC_04_PREMATURE_REMOVAL.value in rules
    assert DiscrepancyRuleCode.DISC_02_UNBOOKED_OCCUPANCY.value in rules
    assert DiscrepancyRuleCode.DISC_07_OVERSTAY.value in rules

def test_diagnostic_service_strips_pii() -> None:
    sanitized = DiagnosticService.sanitize_context(
        {
            "cell_code": "B2",
            "email": "secret@nure.ua",
            "full_name": "Sensitive Name",
            "nested": {"password_hash": "abc", "distance_mm": 140},
        }
    )
    assert "email" not in sanitized
    assert "full_name" not in sanitized
    assert "password_hash" not in sanitized["nested"]
    assert sanitized["cell_code"] == "B2"
    assert sanitized["nested"]["distance_mm"] == 140

def test_gemini_diagnostic_client_interactions_api() -> None:
    payload_json = json.dumps(
        {
            "root_cause": "ADJACENT_CELL_MISPLACEMENT",
            "confidence": 0.95,
            "explanation_uk": "Прилад розміщено у сусідній комірці A3 замість A2.",
            "recommendation_uk": "Перепризначити бронювання на A3.",
            "suggested_fix": {
                "action": "REASSIGN_BOOKING",
                "from_cell_code": "A2",
                "to_cell_code": "A3",
            },
        },
        ensure_ascii=False,
    )
    fake_client = MagicMock()
    fake_client.interactions.create.side_effect = [
        RuntimeError("503 high demand"),
        SimpleNamespace(output_text=payload_json),
    ]

    with patch("app.services.diagnostic_service.genai.Client", return_value=fake_client):
        client = GeminiDiagnosticClient(
            api_key="test-key",
            model="gemini-4-hydrogen",
            fallback_model="gemini-3.5-flash-lite",
            timeout_sec=15.0,
        )
        result = client.analyze("DISC_03_NEIGHBOR_SWAP", {"cell_code": "A2", "neighbor_cell_code": "A3"})

    assert result is not None
    assert result.provider == "gemini:gemini-3.5-flash-lite"
    assert result.root_cause == "ADJACENT_CELL_MISPLACEMENT"
    assert result.confidence == 0.95
    assert result.suggested_fix["action"] == "REASSIGN_BOOKING"
    assert fake_client.interactions.create.call_count == 2
    first_kwargs = fake_client.interactions.create.call_args_list[0].kwargs
    second_kwargs = fake_client.interactions.create.call_args_list[1].kwargs
    assert first_kwargs["model"] == "gemini-4-hydrogen"
    assert second_kwargs["model"] == "gemini-3.5-flash-lite"
    assert first_kwargs["store"] is False
    assert first_kwargs["generation_config"]["thinking_level"] == "low"
    assert first_kwargs["response_format"]["mime_type"] == "application/json"

def test_mathematical_analytics_recompute_summary_and_csv_export(
    client: TestClient,
    db_session: Session,
) -> None:
    admin_hdr = _auth_headers(client, "admin@nure.ua", "AdminPass123!")

    rack = db_session.scalar(select(Rack).where(Rack.code == "rack-lab-01"))
    assert rack is not None
    cell_a2 = db_session.scalar(
        select(Cell).where(Cell.rack_id == rack.id, Cell.cell_code == "A2")
    )
    item_mm = db_session.scalar(select(Item).where(Item.sku == "MM-UNIT-02"))
    student = db_session.scalar(select(User).where(User.email == "vadym.karban@nure.ua"))
    assert cell_a2 and item_mm and student

    target_day = date(2026, 11, 20)
    t0 = datetime.combine(target_day, time(10, 0), tzinfo=timezone.utc)

    db_session.add(
        Booking(
            cell_id=cell_a2.id,
            item_id=item_mm.id,
            user_id=student.id,
            booked_by_label=student.public_label,
            start_time=t0,
            end_time=t0 + timedelta(hours=1),
            status=BookingStatus.COMPLETED.value,
        )
    )
    db_session.add_all(
        [
            StateTransition(
                cell_id=cell_a2.id,
                from_state=CellPhysicalState.EMPTY.value,
                to_state=CellPhysicalState.OCCUPIED.value,
                prev_distance_mm=300,
                new_distance_mm=160,
                derived_height_mm=140,
                stabilization_ms=3000,
                occurred_at=t0 + timedelta(minutes=15),
            ),
            StateTransition(
                cell_id=cell_a2.id,
                from_state=CellPhysicalState.OCCUPIED.value,
                to_state=CellPhysicalState.EMPTY.value,
                prev_distance_mm=160,
                new_distance_mm=300,
                derived_height_mm=0,
                stabilization_ms=3000,
                occurred_at=t0 + timedelta(minutes=45),
            ),
            TelemetryReading(
                cell_id=cell_a2.id,
                ingestion_mode=IngestionMode.STREAM.value,
                distance_mm=160,
                baseline_mm=300,
                estimated_height_mm=140,
                is_present=True,
                sigma_mm=1.2,
                signal_quality=0.97,
                recorded_at=t0 + timedelta(minutes=20),
            ),
        ]
    )
    db_session.commit()

    recomp = client.post(
        "/api/v1/analytics/aggregates/recompute",
        json={"period_date": target_day.isoformat(), "rack_id": str(rack.id), "include_hourly": True},
        headers=admin_hdr,
    )
    assert recomp.status_code == 200
    agg_list = recomp.json()["aggregates"]
    hour_10 = [
        a for a in agg_list if a["cell_id"] == str(cell_a2.id) and a["period_hour"] == 10
    ]
    assert len(hour_10) == 1
    assert hour_10[0]["occupancy_rate_pct"] == 50.0
    assert hour_10[0]["idle_booking_ratio_pct"] == 50.0
    assert hour_10[0]["space_utilization_pct"] == 50.0
    assert hour_10[0]["turnover_count"] == 1
    assert hour_10[0]["avg_duration_sec"] == 1800

    summary_resp = client.get(
        f"/api/v1/analytics/racks/{rack.id}/summary?lookback_days=7",
        headers=admin_hdr,
    )
    assert summary_resp.status_code == 200
    summary = summary_resp.json()
    assert summary["total_cells"] == 4
    assert len(summary["sensor_health"]) == 4

    csv_resp = client.get(
        f"/api/v1/analytics/aggregates/export?period_date={target_day.isoformat()}",
        headers={**admin_hdr, "Accept-Language": "uk"},
    )
    assert csv_resp.status_code == 200
    assert "application/csv" in csv_resp.headers["content-type"]
    assert csv_resp.content.startswith(b"\xef\xbb\xbf")
    csv_text = csv_resp.content.decode("utf-8-sig")
    assert "Зайнятість (%)" in csv_text
    assert ";" in csv_text
    assert "50.00" in csv_text

def test_stream_clock_skew_normalization(client: TestClient, db_session: Session) -> None:
    dev_hdr = {"X-Device-Token": DEMO_RACK_DEVICE_TOKEN, "X-Rack-Code": "rack-lab-01"}
    skewed_ts = datetime.now(timezone.utc) - timedelta(days=25)
    before = datetime.now(timezone.utc)
    resp = client.post(
        "/api/v1/telemetry/stream",
        json={
            "rack_id": "rack-lab-01",
            "cell_code": "A1",
            "distance_mm": 220,
            "is_present": False,
            "recorded_at": skewed_ts.isoformat(),
        },
        headers=dev_hdr,
    )
    after = datetime.now(timezone.utc)
    assert resp.status_code == 201, resp.text
    reading = db_session.scalar(
        select(TelemetryReading).where(TelemetryReading.id == resp.json()["reading_id"])
    )
    assert reading is not None
    rec = reading.recorded_at if reading.recorded_at.tzinfo else reading.recorded_at.replace(tzinfo=timezone.utc)
    assert abs((rec - before).total_seconds()) <= 10 or abs((rec - after).total_seconds()) <= 10

def test_disc_06_steady_state_guard(client: TestClient, db_session: Session) -> None:
    admin_hdr = _auth_headers(client, "admin@nure.ua", "AdminPass123!")
    now_utc = datetime.now(timezone.utc)
    rack = db_session.scalar(select(Rack).where(Rack.code == "rack-lab-01"))
    assert rack is not None
    cell_a1 = db_session.scalar(select(Cell).where(Cell.rack_id == rack.id, Cell.cell_code == "A1"))
    item_osc = db_session.scalar(select(Item).where(Item.sku == "OSC-FNIRSI-01"))
    student = db_session.scalar(select(User).where(User.email == "vadym.karban@nure.ua"))
    assert cell_a1 and item_osc and student

    cell_a1.baseline_mm = 300
    cell_a1.physical_state = CellPhysicalState.OCCUPIED.value
    cell_a1.logical_status = CellLogicalStatus.CONFIRMED_OCCUPIED.value
    cell_a1.last_distance_mm = 173
    db_session.add(
        Booking(
            cell_id=cell_a1.id,
            item_id=item_osc.id,
            user_id=student.id,
            booked_by_label=student.public_label,
            start_time=now_utc - timedelta(hours=1),
            end_time=now_utc + timedelta(hours=2),
            status=BookingStatus.CONFIRMED.value,
        )
    )
    db_session.add(
        StateTransition(
            cell_id=cell_a1.id,
            from_state=CellPhysicalState.EMPTY.value,
            to_state=CellPhysicalState.OCCUPIED.value,
            prev_distance_mm=300,
            new_distance_mm=145,
            derived_height_mm=155,
            stabilization_ms=3000,
            occurred_at=now_utc - timedelta(seconds=30),
        )
    )
    r1 = TelemetryReading(
        cell_id=cell_a1.id,
        ingestion_mode=IngestionMode.STREAM.value,
        distance_mm=145,
        baseline_mm=300,
        estimated_height_mm=155,
        is_present=True,
        sigma_mm=0.5,
        signal_quality=0.95,
        recorded_at=now_utc - timedelta(seconds=6),
    )
    r2 = TelemetryReading(
        cell_id=cell_a1.id,
        ingestion_mode=IngestionMode.STREAM.value,
        distance_mm=173,
        baseline_mm=300,
        estimated_height_mm=127,
        is_present=True,
        sigma_mm=0.5,
        signal_quality=0.95,
        recorded_at=now_utc - timedelta(seconds=3),
    )
    db_session.add_all([r1, r2])
    db_session.commit()

    eval_moving = client.post(
        "/api/v1/discrepancies/evaluate",
        json={"rack_id": str(rack.id)},
        headers=admin_hdr,
    )
    assert eval_moving.status_code == 200
    moving_rules = [d["rule_code"] for d in eval_moving.json()["created"]]
    assert DiscrepancyRuleCode.DISC_06_DIMENSION_MISMATCH.value not in moving_rules

    db_session.delete(r1)
    db_session.add_all(
        [
            TelemetryReading(
                cell_id=cell_a1.id,
                ingestion_mode=IngestionMode.STREAM.value,
                distance_mm=174,
                baseline_mm=300,
                estimated_height_mm=126,
                is_present=True,
                sigma_mm=0.5,
                signal_quality=0.95,
                recorded_at=now_utc - timedelta(seconds=2),
            ),
            TelemetryReading(
                cell_id=cell_a1.id,
                ingestion_mode=IngestionMode.STREAM.value,
                distance_mm=173,
                baseline_mm=300,
                estimated_height_mm=127,
                is_present=True,
                sigma_mm=0.5,
                signal_quality=0.95,
                recorded_at=now_utc - timedelta(seconds=1),
            ),
        ]
    )
    db_session.commit()

    eval_steady = client.post(
        "/api/v1/discrepancies/evaluate",
        json={"rack_id": str(rack.id)},
        headers=admin_hdr,
    )
    assert eval_steady.status_code == 200
    steady_rules = [d["rule_code"] for d in eval_steady.json()["created"]]
    assert DiscrepancyRuleCode.DISC_06_DIMENSION_MISMATCH.value in steady_rules

def test_cancel_booking_resets_reserved_expired(client: TestClient, db_session: Session) -> None:
    admin_hdr = _auth_headers(client, "admin@nure.ua", "AdminPass123!")
    now_utc = datetime.now(timezone.utc)
    rack = db_session.scalar(select(Rack).where(Rack.code == "rack-lab-01"))
    assert rack is not None
    cell_a1 = db_session.scalar(select(Cell).where(Cell.rack_id == rack.id, Cell.cell_code == "A1"))
    item_osc = db_session.scalar(select(Item).where(Item.sku == "OSC-FNIRSI-01"))
    student = db_session.scalar(select(User).where(User.email == "vadym.karban@nure.ua"))
    assert cell_a1 and item_osc and student

    booking = Booking(
        cell_id=cell_a1.id,
        item_id=item_osc.id,
        user_id=student.id,
        booked_by_label=student.public_label,
        start_time=now_utc - timedelta(hours=3),
        end_time=now_utc - timedelta(hours=1),
        status=BookingStatus.CONFIRMED.value,
    )
    db_session.add(booking)
    cell_a1.physical_state = CellPhysicalState.EMPTY.value
    cell_a1.logical_status = CellLogicalStatus.RESERVED_EXPIRED.value
    db_session.commit()

    resp = client.patch(f"/api/v1/bookings/{booking.id}/cancel", headers=admin_hdr)
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == BookingStatus.CANCELLED.value

    db_session.expire_all()
    reloaded = db_session.get(Cell, cell_a1.id)
    assert reloaded is not None
    assert reloaded.logical_status == CellLogicalStatus.FREE.value
