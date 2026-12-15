import argparse
import hashlib
import json
import sys
import httpx

DEMO_DEVICE_TOKEN = "srk_dev_nure_lab01_demo_token"

def run_smoke_test(base_url: str) -> None:
    passed = 0
    total = 12

    with httpx.Client(base_url=base_url, timeout=15.0) as client:
        r = client.get("/api/v1/health")
        r.raise_for_status()
        h = r.json()
        assert h["status"] == "ok" and h["database"] == "connected", h
        passed += 1
        print(f"[{passed}/{total}] Health & PostgreSQL: OK ({h['timestamp_utc']})")

        login_resp = client.post(
            "/api/v1/auth/login",
            json={"email": "admin@nure.ua", "password": "AdminPass123!"},
        )
        login_resp.raise_for_status()
        token = login_resp.json()["access_token"]
        admin_hdr = {"Authorization": f"Bearer {token}"}
        passed += 1
        print(f"[{passed}/{total}] JWT Auth (ADMIN): OK")

        sys_health = client.get("/api/v1/admin/system/health", headers=admin_hdr)
        sys_health.raise_for_status()
        sh = sys_health.json()
        assert len(sh["table_row_counts"]) >= 14, sh
        passed += 1
        print(f"[{passed}/{total}] Admin System Health: {len(sh['table_row_counts'])} tables OK")

        items_uk = client.get(
            "/api/v1/items",
            headers={**admin_hdr, "Accept-Language": "uk", "X-Unit-System": "metric"},
        )
        items_uk.raise_for_status()
        items_en = client.get(
            "/api/v1/items",
            headers={**admin_hdr, "Accept-Language": "en", "X-Unit-System": "imperial"},
        )
        items_en.raise_for_status()
        assert items_uk.json()[0]["expected_height"]["display_unit"] == "мм"
        assert items_en.json()[0]["expected_height"]["display_unit"] == "in"
        passed += 1
        print(f"[{passed}/{total}] i18n & Unit Conversion (uk/мм <-> en/in): OK")

        settings_resp = client.get("/api/v1/settings", headers=admin_hdr)
        settings_resp.raise_for_status()
        assert len(settings_resp.json()) >= 3
        passed += 1
        print(f"[{passed}/{total}] System Settings: {len(settings_resp.json())} entries OK")

        racks_resp = client.get("/api/v1/racks", headers=admin_hdr)
        racks_resp.raise_for_status()
        rack = next(x for x in racks_resp.json() if x["code"] == "rack-lab-01")
        assert rack["rows_count"] == 1 and rack["cols_count"] == 4, rack
        scheme_resp = client.get(f"/api/v1/racks/{rack['id']}/scheme", headers=admin_hdr)
        scheme_resp.raise_for_status()
        cells = scheme_resp.json()["cells"]
        assert [c["cell_code"] for c in cells] == ["A1", "A2", "A3", "A4"], cells
        passed += 1
        print(f"[{passed}/{total}] Rack 1x4 Scheme ({rack['code']}): {[c['cell_code'] + ':' + str(c['baseline']['mm']) + 'mm' for c in cells]}")

        summary_resp = client.get(f"/api/v1/analytics/racks/{rack['id']}/summary", headers=admin_hdr)
        summary_resp.raise_for_status()
        assert summary_resp.json()["total_cells"] == 4
        passed += 1
        print(f"[{passed}/{total}] Analytics Summary: total_cells={summary_resp.json()['total_cells']}")

        csv_resp = client.get(
            "/api/v1/analytics/aggregates/export",
            headers={**admin_hdr, "Accept-Language": "uk"},
        )
        csv_resp.raise_for_status()
        assert csv_resp.content.startswith(b"\xef\xbb\xbf")
        assert ";" in csv_resp.content.decode("utf-8-sig")
        passed += 1
        print(f"[{passed}/{total}] Analytics CSV Export (UTF-8 BOM + semicolon): {len(csv_resp.content)} bytes OK")

        disc_resp = client.get("/api/v1/discrepancies", headers=admin_hdr)
        disc_resp.raise_for_status()
        passed += 1
        print(f"[{passed}/{total}] Discrepancies Query: {len(disc_resp.json())} records")

        audits = client.get("/api/v1/admin/audit-logs?limit=20", headers=admin_hdr)
        audits.raise_for_status()
        certs = client.get("/api/v1/admin/certificates", headers=admin_hdr)
        certs.raise_for_status()
        export_resp = client.get("/api/v1/admin/export", headers=admin_hdr)
        export_resp.raise_for_status()
        bundle = export_resp.json()
        canonical = json.dumps(bundle["data"], sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        actual_sha = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        assert actual_sha == bundle["sha256_checksum"], (actual_sha, bundle["sha256_checksum"])
        passed += 1
        print(f"[{passed}/{total}] Admin Audit/Certs/Export SHA-256 Verified: {actual_sha[:16]}...")

        purge_resp = client.post(
            "/api/v1/admin/maintenance/purge-expired",
            json={"dry_run": True, "telemetry_retention_days": 30},
            headers=admin_hdr,
        )
        purge_resp.raise_for_status()
        assert purge_resp.json()["dry_run"] is True
        passed += 1
        print(f"[{passed}/{total}] Retention Purge Dry-Run: affected={purge_resp.json()['telemetry_readings_affected']}")

        dev_hdr = {"X-Device-Token": DEMO_DEVICE_TOKEN, "X-Rack-Code": "rack-lab-01"}
        dev_cfg = client.get("/api/v1/telemetry/config", headers=dev_hdr)
        dev_cfg.raise_for_status()
        cfg_json = dev_cfg.json()
        assert [c["cell_code"] for c in cfg_json["cells"]] == ["A1", "A2", "A3", "A4"]
        assert cfg_json["server_time_utc"].endswith("Z")
        bad_dev = client.get("/api/v1/telemetry/config", headers={"X-Device-Token": "invalid"})
        assert bad_dev.status_code == 401
        passed += 1
        print(f"[{passed}/{total}] IoT Device Sync & Auth Guard: 1x4 config OK, invalid token -> 401")

    print(f"ALL DEPLOYMENT SMOKE CHECKS PASSED ({passed}/{total})")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Перевірка розгортання SmartRack API")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000", help="Базова адреса розгорнутого API")
    args = parser.parse_args()
    try:
        run_smoke_test(args.base_url)
    except Exception as exc:
        print(f"SMOKE TEST FAILED: {exc}", file=sys.stderr)
        sys.exit(1)
