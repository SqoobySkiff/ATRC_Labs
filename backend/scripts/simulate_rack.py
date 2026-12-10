import argparse
from datetime import datetime, timedelta, timezone
import json
import httpx

DEMO_DEVICE_TOKEN = "srk_dev_nure_lab01_demo_token"

def run_simulation(base_url: str) -> None:
    headers = {
        "X-Device-Token": DEMO_DEVICE_TOKEN,
        "X-Rack-Code": "rack-lab-01",
        "Accept-Language": "uk",
    }
    with httpx.Client(base_url=base_url, timeout=10.0) as client:
        health = client.get("/api/v1/health")
        health.raise_for_status()
        print("1) Health check:", health.json())

        cfg_resp = client.get(
            "/api/v1/telemetry/config",
            params={"firmware_version": "1.3.0"},
            headers=headers,
        )
        cfg_resp.raise_for_status()
        print("2) Device config sync (1x4):", json.dumps(cfg_resp.json(), ensure_ascii=False))

        cal_resp = client.post(
            "/api/v1/telemetry/calibration",
            json={
                "rack_id": "rack-lab-01",
                "cell_code": "A1",
                "baseline_mm": 280,
                "threshold_delta_mm": 25,
                "hysteresis_mm": 10,
                "debounce_ms": 3000,
                "sample_sigma_mm": 0.95,
                "source": "DEVICE_CLI",
                "firmware_version": "1.3.0",
            },
            headers=headers,
        )
        cal_resp.raise_for_status()
        print("3) Device calibration A1:", json.dumps(cal_resp.json(), ensure_ascii=False))

        stream_payload = {
            "rack_id": "rack-lab-01",
            "cell_code": "A2",
            "distance_mm": 140,
            "is_present": True,
            "sigma_mm": 1.1,
            "signal_quality": 0.97,
        }
        stream_resp = client.post("/api/v1/telemetry/stream", json=stream_payload, headers=headers)
        stream_resp.raise_for_status()
        print("4) Stream telemetry A2 -> OCCUPIED:", json.dumps(stream_resp.json(), ensure_ascii=False))

        t0 = datetime.now(timezone.utc) - timedelta(seconds=30)
        batch_payload = {
            "rack_id": "rack-lab-01",
            "firmware_version": "1.3.0",
            "sent_at": datetime.now(timezone.utc).isoformat(),
            "readings": [
                {
                    "cell_code": "A3",
                    "timestamp": t0.isoformat(),
                    "distance_mm": 185,
                    "baseline_mm": 300,
                    "is_present": True,
                    "signal_quality": 0.96,
                },
                {
                    "cell_code": "A4",
                    "timestamp": (t0 + timedelta(seconds=5)).isoformat(),
                    "distance_mm": 298,
                    "baseline_mm": 300,
                    "is_present": False,
                    "signal_quality": 0.99,
                },
            ],
            "transitions": [
                {
                    "cell_code": "A3",
                    "occurred_at": t0.isoformat(),
                    "from_state": "EMPTY",
                    "to_state": "OCCUPIED",
                    "prev_distance_mm": 299,
                    "new_distance_mm": 185,
                    "stabilization_ms": 3050,
                }
            ],
        }
        b1 = client.post("/api/v1/telemetry/batch", json=batch_payload, headers=headers)
        b1.raise_for_status()
        print("5) Batch upload (1st attempt):", json.dumps(b1.json(), ensure_ascii=False))

        b2 = client.post("/api/v1/telemetry/batch", json=batch_payload, headers=headers)
        b2.raise_for_status()
        print("6) Batch upload (2nd attempt - deduplicated):", json.dumps(b2.json(), ensure_ascii=False))

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Симулятор ESP32 для тестування SmartRack API (1x4)")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000", help="Базова адреса сервера")
    args = parser.parse_args()
    run_simulation(args.base_url)
