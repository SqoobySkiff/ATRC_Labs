from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient

from app.db.seed import DEMO_RACK_DEVICE_TOKEN

def _login(client: TestClient, email: str, password: str) -> str:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]

def test_health_and_auth_rbac(client: TestClient) -> None:
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.json()["database"] == "connected"

    member_token = _login(client, "vadym.karban@nure.ua", "StudentPass123!")
    denied = client.get("/api/v1/users", headers={"Authorization": f"Bearer {member_token}"})
    assert denied.status_code == 403

    admin_token = _login(client, "admin@nure.ua", "AdminPass123!")
    users_resp = client.get("/api/v1/users", headers={"Authorization": f"Bearer {admin_token}"})
    assert users_resp.status_code == 200
    assert len(users_resp.json()) >= 4

def test_rack_creation_scheme_and_qr_lookup(client: TestClient) -> None:
    admin_token = _login(client, "admin@nure.ua", "AdminPass123!")
    headers = {"Authorization": f"Bearer {admin_token}"}

    create_resp = client.post(
        "/api/v1/racks",
        json={
            "code": "rack-test-02",
            "name": "Тестовий стелаж 2х2",
            "location": "Лабораторія 405",
            "rows_count": 2,
            "cols_count": 2,
            "ble_mac_address": "11:22:33:44:55:66",
            "default_baseline_mm": 320,
        },
        headers=headers,
    )
    assert create_resp.status_code == 201, create_resp.text
    rack_data = create_resp.json()
    assert rack_data["device_token"].startswith("srk_dev_")

    scheme_resp = client.get(f"/api/v1/racks/{rack_data['id']}/scheme", headers=headers)
    assert scheme_resp.status_code == 200
    cells = scheme_resp.json()["cells"]
    assert [c["cell_code"] for c in cells] == ["A1", "A2", "B1", "B2"]

    qr_token = cells[0]["qr_token"]
    qr_resp = client.get(f"/api/v1/cells/by-qr/{qr_token}", headers=headers)
    assert qr_resp.status_code == 200
    assert qr_resp.json()["cell"]["cell_code"] == "A1"

def test_ble_calibration_and_audit_logs(client: TestClient) -> None:
    tech_token = _login(client, "tech@nure.ua", "TechPass123!")
    headers = {"Authorization": f"Bearer {tech_token}"}

    racks = client.get("/api/v1/racks", headers=headers).json()
    rack_id = racks[0]["id"]
    cells = client.get(f"/api/v1/racks/{rack_id}/scheme", headers=headers).json()["cells"]
    cell_a2_id = next(c["id"] for c in cells if c["cell_code"] == "A2")

    cal_resp = client.post(
        f"/api/v1/cells/{cell_a2_id}/calibration",
        json={
            "baseline_mm": 285,
            "threshold_delta_mm": 30,
            "hysteresis_mm": 12,
            "debounce_ms": 3500,
            "sample_sigma_mm": 0.9,
            "source": "ANDROID_BLE",
        },
        headers=headers,
    )
    assert cal_resp.status_code == 200, cal_resp.text
    assert cal_resp.json()["new_baseline_mm"]["mm"] == 285

    logs_resp = client.get(f"/api/v1/cells/{cell_a2_id}/calibration-logs", headers=headers)
    assert logs_resp.status_code == 200
    assert len(logs_resp.json()) >= 1

def test_booking_validation_conflict_and_placement_confirm(client: TestClient) -> None:
    student_token = _login(client, "vadym.karban@nure.ua", "StudentPass123!")
    admin_token = _login(client, "admin@nure.ua", "AdminPass123!")
    student_headers = {"Authorization": f"Bearer {student_token}"}
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    racks = client.get("/api/v1/racks", headers=student_headers).json()
    cells = client.get(f"/api/v1/racks/{racks[0]['id']}/scheme", headers=student_headers).json()["cells"]
    cell_a3 = next(c for c in cells if c["cell_code"] == "A3")

    tall_item = client.post(
        "/api/v1/items",
        json={
            "sku": "TALL-999",
            "name_uk": "Великогабаритний штатив",
            "name_en": "Tall Tripod",
            "category": "Аксесуари",
            "expected_height_mm": 295,
            "height_tolerance_mm": 15,
        },
        headers=admin_headers,
    ).json()

    start_dt = datetime.now(timezone.utc) + timedelta(minutes=5)
    end_dt = start_dt + timedelta(hours=2)

    too_tall_resp = client.post(
        "/api/v1/bookings",
        json={
            "cell_id": cell_a3["id"],
            "item_id": tall_item["id"],
            "start_time": start_dt.isoformat(),
            "end_time": end_dt.isoformat(),
        },
        headers=student_headers,
    )
    assert too_tall_resp.status_code == 422

    items = client.get("/api/v1/items", headers=student_headers).json()
    multimeter = next(i for i in items if i["sku"] == "MM-UNIT-02")

    booking_resp = client.post(
        "/api/v1/bookings",
        json={
            "cell_id": cell_a3["id"],
            "item_id": multimeter["id"],
            "start_time": start_dt.isoformat(),
            "end_time": end_dt.isoformat(),
        },
        headers=student_headers,
    )
    assert booking_resp.status_code == 201
    booking_id = booking_resp.json()["id"]

    overlap_resp = client.post(
        "/api/v1/bookings",
        json={
            "cell_id": cell_a3["id"],
            "item_id": multimeter["id"],
            "start_time": (start_dt + timedelta(minutes=30)).isoformat(),
            "end_time": (end_dt + timedelta(minutes=30)).isoformat(),
        },
        headers=student_headers,
    )
    assert overlap_resp.status_code == 409

    client.post(
        "/api/v1/telemetry/stream",
        json={"rack_id": "rack-lab-01", "cell_code": "A3", "distance_mm": 234, "is_present": True},
        headers={"X-Device-Token": DEMO_RACK_DEVICE_TOKEN, "X-Rack-Code": "rack-lab-01"},
    )
    confirm_resp = client.post(
        "/api/v1/placements/confirm",
        json={"booking_id": booking_id, "event_type": "PLACEMENT_CONFIRMED", "source_channel": "ANDROID_QR"},
        headers=student_headers,
    )
    assert confirm_resp.status_code == 201
    assert confirm_resp.json()["sensor_verified"] is True
    assert confirm_resp.json()["booking_status"] == "CONFIRMED"

def test_stream_batch_and_websocket_live_push(client: TestClient) -> None:
    bad_auth = client.post(
        "/api/v1/telemetry/stream",
        json={"rack_id": "rack-lab-01", "cell_code": "A2", "distance_mm": 150, "is_present": True},
        headers={"X-Device-Token": "wrong-token"},
    )
    assert bad_auth.status_code == 401

    dev_headers = {"X-Device-Token": DEMO_RACK_DEVICE_TOKEN, "X-Rack-Code": "rack-lab-01"}
    with client.websocket_connect("/ws/v1/racks/rack-lab-01/live") as ws:
        stream_resp = client.post(
            "/api/v1/telemetry/stream",
            json={"rack_id": "rack-lab-01", "cell_code": "A2", "distance_mm": 145, "is_present": True},
            headers=dev_headers,
        )
        assert stream_resp.status_code == 201
        assert stream_resp.json()["transition_recorded"] is True

        msg1 = ws.receive_json()
        msg2 = ws.receive_json()
        assert msg1["event"] == "CELL_DISTANCE_UPDATED"
        assert msg2["event"] == "TRANSITION_OCCURRED"

    t_batch = datetime.now(timezone.utc) - timedelta(minutes=1)
    batch_body = {
        "rack_id": "rack-lab-01",
        "firmware_version": "1.2.1",
        "sent_at": datetime.now(timezone.utc).isoformat(),
            "readings": [
            {
                "cell_code": "A4",
                "timestamp": t_batch.isoformat(),
                "distance_mm": 190,
                "baseline_mm": 300,
                "is_present": True,
                "signal_quality": 0.95,
            }
        ],
        "transitions": [],
    }
    first = client.post("/api/v1/telemetry/batch", json=batch_body, headers=dev_headers)
    assert first.status_code == 200
    assert first.json()["inserted_readings"] == 1
    second = client.post("/api/v1/telemetry/batch", json=batch_body, headers=dev_headers)
    assert second.status_code == 200
    assert second.json()["deduplicated_readings"] == 1

def test_i18n_units_collation_and_gdpr_lifecycle(client: TestClient) -> None:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "gdpr.student@nure.ua",
            "full_name": "Тестовий Користувач",
            "password": "StrongPassword123!",
            "preferred_locale": "en",
            "unit_system": "imperial",
            "timezone": "America/New_York",
        },
    )
    assert reg.status_code == 201
    token = _login(client, "gdpr.student@nure.ua", "StrongPassword123!")

    items_en = client.get(
        "/api/v1/items",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept-Language": "en-US",
            "X-Unit-System": "imperial",
            "X-Timezone": "America/New_York",
        },
    )
    assert items_en.status_code == 200
    first_item = items_en.json()[0]
    assert first_item["expected_height"]["display_unit"] == "in"
    assert first_item["created_at"]["timezone"] == "America/New_York"
    assert first_item["created_at"]["text_direction"] == "ltr"

    items_uk = client.get(
        "/api/v1/items",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept-Language": "uk-UA",
            "X-Unit-System": "metric",
        },
    )
    assert items_uk.status_code == 200
    assert items_uk.json()[0]["expected_height"]["display_unit"] == "мм"

    assert client.get("/api/v1/analytics/aggregates", headers={"Authorization": f"Bearer {token}"}).status_code == 200
    assert client.get("/api/v1/discrepancies", headers={"Authorization": f"Bearer {token}"}).status_code == 200

    export_resp = client.get("/api/v1/users/me/export", headers={"Authorization": f"Bearer {token}"})
    assert export_resp.status_code == 200
    assert export_resp.json()["profile"]["email"] == "gdpr.student@nure.ua"

    del_resp = client.delete(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {token}", "Accept-Language": "uk"},
    )
    assert del_resp.status_code == 200
    assert "GDPR" in del_resp.json()["message"]

    retry_login = client.post(
        "/api/v1/auth/login",
        json={"email": "gdpr.student@nure.ua", "password": "StrongPassword123!"},
    )
    assert retry_login.status_code == 401

def test_device_config_sync_and_calibration_endpoint(client: TestClient) -> None:
    bad_cfg = client.get(
        "/api/v1/telemetry/config",
        headers={"X-Device-Token": "wrong-token", "X-Rack-Code": "rack-lab-01"},
    )
    assert bad_cfg.status_code == 401

    dev_headers = {"X-Device-Token": DEMO_RACK_DEVICE_TOKEN, "X-Rack-Code": "rack-lab-01"}
    cfg_resp = client.get(
        "/api/v1/telemetry/config",
        params={"firmware_version": "1.3.1", "ble_mac_address": "12:34:56:78:9a:bc"},
        headers=dev_headers,
    )
    assert cfg_resp.status_code == 200, cfg_resp.text
    cfg_body = cfg_resp.json()
    assert cfg_body["rack_code"] == "rack-lab-01"
    assert cfg_body["rows_count"] == 1
    assert cfg_body["cols_count"] == 4
    assert cfg_body["firmware_version"] == "1.3.1"
    assert [c["cell_code"] for c in cfg_body["cells"]] == ["A1", "A2", "A3", "A4"]
    assert cfg_body["server_time_utc"].endswith("Z")

    cal_resp = client.post(
        "/api/v1/telemetry/calibration",
        json={
            "rack_id": "rack-lab-01",
            "cell_code": "A1",
            "baseline_mm": 265,
            "threshold_delta_mm": 25,
            "hysteresis_mm": 10,
            "debounce_ms": 3000,
            "sample_sigma_mm": 1.15,
            "source": "DEVICE_CLI",
            "firmware_version": "1.3.1",
        },
        headers=dev_headers,
    )
    assert cal_resp.status_code == 200, cal_resp.text
    cal_data = cal_resp.json()
    assert cal_data["new_baseline_mm"] == 265
    assert cal_data["sample_sigma_mm"] == 1.15
    assert cal_data["source"] == "DEVICE_CLI"

    err_resp = client.post(
        "/api/v1/telemetry/stream",
        json={
            "rack_id": "rack-lab-01",
            "cell_code": "A1",
            "distance_mm": 0,
            "is_present": False,
            "sensor_error": True,
            "signal_quality": 0.0,
        },
        headers=dev_headers,
    )
    assert err_resp.status_code == 201, err_resp.text
    assert err_resp.json()["physical_state"] == "SENSOR_ERROR"
    assert err_resp.json()["transition_recorded"] is False

    admin_token = _login(client, "admin@nure.ua", "AdminPass123!")
    admin_hdr = {"Authorization": f"Bearer {admin_token}"}
    racks = client.get("/api/v1/racks", headers=admin_hdr).json()
    rack_id = racks[0]["id"]
    cells = client.get(f"/api/v1/racks/{rack_id}/scheme", headers=admin_hdr).json()["cells"]
    cell_a1 = next(c for c in cells if c["cell_code"] == "A1")
    assert cell_a1["baseline"]["mm"] == 265
    logs = client.get(f"/api/v1/cells/{cell_a1['id']}/calibration-logs", headers=admin_hdr).json()
    assert len(logs) == 1
    assert logs[0]["source"] == "DEVICE_CLI"
    assert logs[0]["sample_sigma_mm"] == 1.15

def test_rack_layout_swap_sensors_2d_coords_and_telemetry_routing(client: TestClient) -> None:
    admin_token = _login(client, "admin@nure.ua", "AdminPass123!")
    admin_hdr = {"Authorization": f"Bearer {admin_token}"}
    member_token = _login(client, "vadym.karban@nure.ua", "StudentPass123!")
    member_hdr = {"Authorization": f"Bearer {member_token}"}
    dev_hdr = {"X-Device-Token": DEMO_RACK_DEVICE_TOKEN, "X-Rack-Code": "rack-lab-01"}

    racks = client.get("/api/v1/racks", headers=admin_hdr).json()
    rack_id = racks[0]["id"]
    scheme = client.get(f"/api/v1/racks/{rack_id}/scheme", headers=admin_hdr).json()
    cells = {c["cell_code"]: c for c in scheme["cells"]}

    assert (
        client.post(
            "/api/v1/telemetry/calibration",
            json={
                "rack_id": "rack-lab-01",
                "cell_code": "A2",
                "baseline_mm": 245,
                "threshold_delta_mm": 25,
                "hysteresis_mm": 10,
                "debounce_ms": 3000,
                "sample_sigma_mm": 1.1,
                "source": "DEVICE_CLI",
            },
            headers=dev_hdr,
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/v1/telemetry/calibration",
            json={
                "rack_id": "rack-lab-01",
                "cell_code": "A3",
                "baseline_mm": 226,
                "threshold_delta_mm": 25,
                "hysteresis_mm": 10,
                "debounce_ms": 3000,
                "sample_sigma_mm": 1.2,
                "source": "DEVICE_CLI",
            },
            headers=dev_hdr,
        ).status_code
        == 200
    )

    layout_payload = {
        "rows_count": 2,
        "cols_count": 2,
        "transfer_sensor_calibration": True,
        "cells": [
            {"cell_id": cells["A1"]["id"], "row_index": 1, "col_index": 1, "sensor_code": "A1"},
            {"cell_id": cells["A2"]["id"], "row_index": 1, "col_index": 2, "sensor_code": "A3"},
            {"cell_id": cells["A3"]["id"], "row_index": 2, "col_index": 1, "sensor_code": "A2"},
            {"cell_id": cells["A4"]["id"], "row_index": 2, "col_index": 2, "sensor_code": "A4"},
        ],
    }

    forbidden = client.put(f"/api/v1/racks/{rack_id}/layout", json=layout_payload, headers=member_hdr)
    assert forbidden.status_code == 403

    bad_dup = {
        "rows_count": 2,
        "cols_count": 2,
        "transfer_sensor_calibration": True,
        "cells": [
            {"cell_id": cells["A1"]["id"], "row_index": 1, "col_index": 1, "sensor_code": "A1"},
            {"cell_id": cells["A2"]["id"], "row_index": 1, "col_index": 1, "sensor_code": "A3"},
            {"cell_id": cells["A3"]["id"], "row_index": 2, "col_index": 1, "sensor_code": "A2"},
            {"cell_id": cells["A4"]["id"], "row_index": 2, "col_index": 2, "sensor_code": "A4"},
        ],
    }
    assert client.put(f"/api/v1/racks/{rack_id}/layout", json=bad_dup, headers=admin_hdr).status_code == 422

    ok_resp = client.put(f"/api/v1/racks/{rack_id}/layout", json=layout_payload, headers=admin_hdr)
    assert ok_resp.status_code == 200, ok_resp.text
    updated_scheme = ok_resp.json()
    assert updated_scheme["rack"]["rows_count"] == 2
    assert updated_scheme["rack"]["cols_count"] == 2
    by_code = {c["cell_code"]: c for c in updated_scheme["cells"]}
    assert by_code["A2"]["sensor_code"] == "A3"
    assert by_code["A2"]["baseline"]["mm"] == 226
    assert by_code["A3"]["sensor_code"] == "A2"
    assert by_code["A3"]["baseline"]["mm"] == 245
    assert by_code["A3"]["row_index"] == 2 and by_code["A3"]["col_index"] == 1

    stream_resp = client.post(
        "/api/v1/telemetry/stream",
        json={
            "rack_id": "rack-lab-01",
            "cell_code": "A3",
            "distance_mm": 150,
            "is_present": True,
            "signal_quality": 0.96,
        },
        headers=dev_hdr,
    )
    assert stream_resp.status_code == 201, stream_resp.text
    assert stream_resp.json()["cell_code"] == "A2"
    assert stream_resp.json()["physical_state"] == "OCCUPIED"

    after_scheme = client.get(f"/api/v1/racks/{rack_id}/scheme", headers=admin_hdr).json()
    after_by_code = {c["cell_code"]: c for c in after_scheme["cells"]}
    assert after_by_code["A2"]["last_distance"]["mm"] == 150
    assert after_by_code["A2"]["physical_state"] == "OCCUPIED"
    assert after_by_code["A3"]["physical_state"] == "EMPTY"

    cfg_resp = client.get("/api/v1/telemetry/config", headers=dev_hdr)
    assert cfg_resp.status_code == 200
    assert [c["cell_code"] for c in cfg_resp.json()["cells"]] == ["A1", "A2", "A3", "A4"]
    cfg_by_sensor = {c["cell_code"]: c for c in cfg_resp.json()["cells"]}
    assert cfg_by_sensor["A3"]["baseline_mm"] == 226
    assert cfg_by_sensor["A2"]["baseline_mm"] == 245

def test_remote_calibration_job_lifecycle(client: TestClient) -> None:
    admin_token = _login(client, "admin@nure.ua", "AdminPass123!")
    admin_hdr = {"Authorization": f"Bearer {admin_token}"}
    member_token = _login(client, "vadym.karban@nure.ua", "StudentPass123!")
    member_hdr = {"Authorization": f"Bearer {member_token}"}
    dev_hdr = {"X-Device-Token": DEMO_RACK_DEVICE_TOKEN, "X-Rack-Code": "rack-lab-01"}

    racks = client.get("/api/v1/racks", headers=admin_hdr).json()
    rack_id = racks[0]["id"]

    assert (
        client.post(
            f"/api/v1/racks/{rack_id}/calibrate-remote",
            json={"only_empty": True},
            headers=member_hdr,
        ).status_code
        == 403
    )

    assert (
        client.post(
            "/api/v1/telemetry/stream",
            json={
                "rack_id": "rack-lab-01",
                "cell_code": "A4",
                "distance_mm": 120,
                "is_present": True,
                "signal_quality": 0.95,
            },
            headers=dev_hdr,
        ).status_code
        == 201
    )

    start_resp = client.post(
        f"/api/v1/racks/{rack_id}/calibrate-remote",
        json={"only_empty": True},
        headers=admin_hdr,
    )
    assert start_resp.status_code == 200, start_resp.text
    job = start_resp.json()
    assert job["status"] == "QUEUED"
    assert job["total_cells"] == 3
    assert [c["cell_code"] for c in job["cells"]] == ["A1", "A2", "A3"]

    poll1 = client.get("/api/v1/telemetry/commands", params={"firmware_version": "1.4.0"}, headers=dev_hdr)
    assert poll1.status_code == 200
    cmd1 = poll1.json()
    assert cmd1["has_command"] is True
    assert cmd1["action"] == "CALIBRATE_ZERO"
    assert cmd1["cells"] == ["A1", "A2", "A3"]

    poll2 = client.get("/api/v1/telemetry/commands", headers=dev_hdr)
    assert poll2.status_code == 200
    assert poll2.json()["has_command"] is False

    for idx, code in enumerate(["A1", "A2"], start=1):
        cal = client.post(
            "/api/v1/telemetry/calibration",
            json={
                "rack_id": "rack-lab-01",
                "cell_code": code,
                "baseline_mm": 220 + idx,
                "threshold_delta_mm": 25,
                "hysteresis_mm": 10,
                "debounce_ms": 3000,
                "sample_sigma_mm": 0.85,
                "source": "WEB_REMOTE",
            },
            headers=dev_hdr,
        )
        assert cal.status_code == 200

    mid = client.get(f"/api/v1/racks/{rack_id}/calibrate-remote", headers=admin_hdr).json()
    assert mid["status"] == "RUNNING"
    assert mid["completed_cells"] == 2
    assert mid["progress_pct"] == 67

    rep = client.post(
        "/api/v1/telemetry/commands/report",
        json={"job_id": cmd1["job_id"], "cell_code": "A3", "status": "FAILED", "reason": "UNSTABLE_SIGNAL"},
        headers=dev_hdr,
    )
    assert rep.status_code == 200
    final_job = rep.json()["job"]
    assert final_job["status"] == "PARTIAL_FAILED"
    assert final_job["completed_cells"] == 2
    assert final_job["failed_cells"] == 1
    assert final_job["progress_pct"] == 100
