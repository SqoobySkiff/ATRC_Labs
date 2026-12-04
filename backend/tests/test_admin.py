from datetime import datetime, timedelta, timezone

from cryptography import x509
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.cell import Cell
from app.models.enums import IngestionMode
from app.models.rack import Rack
from app.models.telemetry import TelemetryReading

def _auth_headers(client: TestClient, email: str, password: str) -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}

def test_admin_user_lifecycle_rbac_and_audit_logs(client: TestClient) -> None:
    admin_hdr = _auth_headers(client, "admin@nure.ua", "AdminPass123!")
    student_hdr = _auth_headers(client, "vadym.karban@nure.ua", "StudentPass123!")

    forbidden = client.get("/api/v1/admin/system/health", headers=student_hdr)
    assert forbidden.status_code == 403

    health = client.get("/api/v1/admin/system/health", headers=admin_hdr)
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert "certificates" in health.json()["table_row_counts"]

    created = client.post(
        "/api/v1/admin/users",
        json={
            "email": "staff.engineer@nure.ua",
            "full_name": "Інженер Лабораторії",
            "password": "InitPassword123!",
            "role": "TECHNICIAN",
        },
        headers=admin_hdr,
    )
    assert created.status_code == 201
    new_user_id = created.json()["id"]

    me_admin = client.get("/api/v1/users/me", headers=admin_hdr).json()
    self_lock = client.patch(
        f"/api/v1/admin/users/{me_admin['id']}/status",
        json={"is_active": False},
        headers=admin_hdr,
    )
    assert self_lock.status_code == 422

    deactivate = client.patch(
        f"/api/v1/admin/users/{new_user_id}/status",
        json={"is_active": False},
        headers=admin_hdr,
    )
    assert deactivate.status_code == 200
    assert deactivate.json()["is_active"] is False

    blocked_login = client.post(
        "/api/v1/auth/login",
        json={"email": "staff.engineer@nure.ua", "password": "InitPassword123!"},
    )
    assert blocked_login.status_code == 401

    reactivate = client.patch(
        f"/api/v1/admin/users/{new_user_id}/status",
        json={"is_active": True},
        headers=admin_hdr,
    )
    assert reactivate.status_code == 200

    reset = client.post(
        f"/api/v1/admin/users/{new_user_id}/reset-password",
        json={"new_password": "BrandNewPass456!"},
        headers=admin_hdr,
    )
    assert reset.status_code == 200

    new_login = client.post(
        "/api/v1/auth/login",
        json={"email": "staff.engineer@nure.ua", "password": "BrandNewPass456!"},
    )
    assert new_login.status_code == 200

    audits = client.get(
        "/api/v1/admin/audit-logs?action_type=USER_PASSWORD_RESET",
        headers=admin_hdr,
    )
    assert audits.status_code == 200
    assert len(audits.json()) >= 1

def test_admin_retention_purge_dry_run_and_execute(
    client: TestClient,
    db_session: Session,
) -> None:
    admin_hdr = _auth_headers(client, "admin@nure.ua", "AdminPass123!")
    cell_a1 = db_session.scalar(select(Cell).where(Cell.cell_code == "A1"))
    assert cell_a1 is not None

    old_ts = datetime.now(timezone.utc) - timedelta(days=45)
    db_session.add(
        TelemetryReading(
            cell_id=cell_a1.id,
            ingestion_mode=IngestionMode.STREAM.value,
            distance_mm=150,
            baseline_mm=300,
            estimated_height_mm=150,
            is_present=True,
            recorded_at=old_ts,
        )
    )
    db_session.commit()

    dry_resp = client.post(
        "/api/v1/admin/maintenance/purge-expired",
        json={"dry_run": True, "telemetry_retention_days": 30},
        headers=admin_hdr,
    )
    assert dry_resp.status_code == 200
    assert dry_resp.json()["dry_run"] is True
    assert dry_resp.json()["telemetry_readings_affected"] == 1

    exec_resp = client.post(
        "/api/v1/admin/maintenance/purge-expired",
        json={"dry_run": False, "telemetry_retention_days": 30},
        headers=admin_hdr,
    )
    assert exec_resp.status_code == 200
    assert exec_resp.json()["telemetry_readings_affected"] == 1

    after_resp = client.post(
        "/api/v1/admin/maintenance/purge-expired",
        json={"dry_run": True, "telemetry_retention_days": 30},
        headers=admin_hdr,
    )
    assert after_resp.json()["telemetry_readings_affected"] == 0

def test_admin_backup_export_import_and_checksum_validation(
    client: TestClient,
) -> None:
    admin_hdr = _auth_headers(client, "admin@nure.ua", "AdminPass123!")

    bkp_resp = client.post("/api/v1/admin/backups", headers=admin_hdr)
    assert bkp_resp.status_code == 201
    backup_id = bkp_resp.json()["backup_id"]
    checksum = bkp_resp.json()["sha256_checksum"]
    assert len(checksum) == 64

    list_resp = client.get("/api/v1/admin/backups", headers=admin_hdr)
    assert list_resp.status_code == 200
    assert any(b["backup_id"] == backup_id for b in list_resp.json())

    dl_resp = client.get(f"/api/v1/admin/backups/{backup_id}", headers=admin_hdr)
    assert dl_resp.status_code == 200
    bundle = dl_resp.json()
    assert bundle["sha256_checksum"] == checksum

    bad_import = client.post(
        "/api/v1/admin/import",
        json={"sha256_checksum": "0" * 64, "dry_run": False, "data": bundle["data"]},
        headers=admin_hdr,
    )
    assert bad_import.status_code == 422

    client.put(
        "/api/v1/settings/telemetry.retention_days",
        json={"value_json": {"days": 99}},
        headers=admin_hdr,
    )

    restore_resp = client.post(
        "/api/v1/admin/import",
        json={"sha256_checksum": checksum, "dry_run": False, "data": bundle["data"]},
        headers=admin_hdr,
    )
    assert restore_resp.status_code == 200
    assert restore_resp.json()["settings_upserted"] >= 3

    settings_after = client.get("/api/v1/settings", headers=admin_hdr).json()
    retention_row = next(s for s in settings_after if s["key"] == "telemetry.retention_days")
    assert retention_row["value_json"]["days"] == 30

def test_admin_x509_certificates_issue_rotate_and_revoke(
    client: TestClient,
    db_session: Session,
) -> None:
    admin_hdr = _auth_headers(client, "admin@nure.ua", "AdminPass123!")
    rack = db_session.scalar(select(Rack).where(Rack.code == "rack-lab-01"))
    assert rack is not None

    issued = client.post(
        "/api/v1/admin/certificates/issue",
        json={
            "common_name": "rack-lab-01.smartrack.local",
            "cert_type": "IOT_DEVICE",
            "validity_days": 365,
            "rack_id": str(rack.id),
        },
        headers=admin_hdr,
    )
    assert issued.status_code == 201
    cert_data = issued.json()
    assert cert_data["effective_status"] == "ACTIVE"
    assert "BEGIN CERTIFICATE" in cert_data["certificate_pem"]
    assert "BEGIN PRIVATE KEY" in cert_data["private_key_pem"]

    parsed_cert = x509.load_pem_x509_certificate(cert_data["certificate_pem"].encode("utf-8"))
    assert parsed_cert.not_valid_after_utc > datetime.now(timezone.utc)

    rotated = client.post(
        f"/api/v1/admin/certificates/{cert_data['id']}/rotate",
        json={"validity_days": 180},
        headers=admin_hdr,
    )
    assert rotated.status_code == 200
    new_cert = rotated.json()
    assert new_cert["id"] != cert_data["id"]
    assert new_cert["serial_number"] != cert_data["serial_number"]

    revoked = client.post(
        f"/api/v1/admin/certificates/{new_cert['id']}/revoke",
        headers=admin_hdr,
    )
    assert revoked.status_code == 200
    assert revoked.json()["effective_status"] == "REVOKED"

    all_certs = client.get("/api/v1/admin/certificates", headers=admin_hdr)
    assert all_certs.status_code == 200
    assert len(all_certs.json()) == 2
    assert all(c["effective_status"] == "REVOKED" for c in all_certs.json())
