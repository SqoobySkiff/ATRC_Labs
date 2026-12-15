from copy import deepcopy
from datetime import datetime, timezone
from threading import Lock
from uuid import uuid4

from app.models.cell import Cell

class CalibrationJobManager:

    def __init__(self) -> None:
        self._lock = Lock()
        self._jobs_by_rack: dict[str, dict] = {}
        self._pending_by_rack: dict[str, list[str]] = {}

    def start_job(self, rack_id: str, rack_code: str, cells: list[Cell]) -> dict:
        now_iso = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        ordered = sorted(cells, key=lambda c: (c.row_index, c.col_index))
        sensor_codes = [c.sensor_code for c in ordered]
        job = {
            "job_id": str(uuid4()),
            "rack_id": rack_id,
            "rack_code": rack_code,
            "status": "QUEUED",
            "total_cells": len(ordered),
            "completed_cells": 0,
            "failed_cells": 0,
            "progress_pct": 0,
            "created_at_utc": now_iso,
            "updated_at_utc": now_iso,
            "cells": [
                {
                    "cell_id": str(c.id),
                    "cell_code": c.cell_code,
                    "sensor_code": c.sensor_code,
                    "status": "PENDING",
                    "prev_baseline_mm": c.baseline_mm,
                    "new_baseline_mm": None,
                    "sample_sigma_mm": None,
                    "error": None,
                    "finished_at_utc": None,
                }
                for c in ordered
            ],
        }
        with self._lock:
            self._jobs_by_rack[rack_id] = job
            self._pending_by_rack[rack_id] = sensor_codes
            return deepcopy(job)

    def get_job(self, rack_id: str) -> dict | None:
        with self._lock:
            job = self._jobs_by_rack.get(rack_id)
            return deepcopy(job) if job is not None else None

    def poll_pending_command(self, rack_id: str) -> tuple[dict, dict | None]:
        with self._lock:
            sensor_codes = self._pending_by_rack.pop(rack_id, None)
            job = self._jobs_by_rack.get(rack_id)
            if not sensor_codes or job is None or job["status"] == "CANCELLED":
                return (
                    {
                        "has_command": False,
                        "job_id": None,
                        "action": None,
                        "cells": [],
                        "samples": 25,
                    },
                    None,
                )

            now_iso = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
            job["status"] = "RUNNING"
            job["updated_at_utc"] = now_iso
            for entry in job["cells"]:
                if entry["status"] == "PENDING":
                    entry["status"] = "CALIBRATING"
                    break

            cmd = {
                "has_command": True,
                "job_id": job["job_id"],
                "action": "CALIBRATE_ZERO",
                "cells": list(sensor_codes),
                "samples": 25,
            }
            return cmd, deepcopy(job)

    def record_cell_result(
        self,
        rack_id: str,
        sensor_code: str,
        prev_baseline_mm: int,
        new_baseline_mm: int | None,
        sample_sigma_mm: float | None,
        success: bool = True,
        error: str | None = None,
    ) -> dict | None:
        with self._lock:
            job = self._jobs_by_rack.get(rack_id)
            if job is None or job["status"] not in ("QUEUED", "RUNNING"):
                return None

            target = next((c for c in job["cells"] if c["sensor_code"] == sensor_code), None)
            if target is None:
                return None

            now_iso = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
            job["status"] = "RUNNING"
            target["prev_baseline_mm"] = prev_baseline_mm
            target["finished_at_utc"] = now_iso
            if success:
                target["status"] = "DONE"
                target["new_baseline_mm"] = new_baseline_mm
                target["sample_sigma_mm"] = sample_sigma_mm
                target["error"] = None
            else:
                target["status"] = "FAILED"
                target["error"] = error or "CALIBRATION_FAILED"

            for entry in job["cells"]:
                if entry["status"] == "PENDING":
                    entry["status"] = "CALIBRATING"
                    break

            done_count = sum(1 for c in job["cells"] if c["status"] == "DONE")
            fail_count = sum(1 for c in job["cells"] if c["status"] == "FAILED")
            finished_count = done_count + fail_count
            total = max(1, job["total_cells"])
            job["completed_cells"] = done_count
            job["failed_cells"] = fail_count
            job["progress_pct"] = min(100, int(round((finished_count / total) * 100)))
            job["updated_at_utc"] = now_iso

            if finished_count >= job["total_cells"]:
                job["status"] = "COMPLETED" if fail_count == 0 else "PARTIAL_FAILED"

            return deepcopy(job)

    def cancel_job(self, rack_id: str) -> dict | None:
        with self._lock:
            self._pending_by_rack.pop(rack_id, None)
            job = self._jobs_by_rack.get(rack_id)
            if job is None:
                return None
            if job["status"] in ("QUEUED", "RUNNING"):
                now_iso = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
                job["status"] = "CANCELLED"
                job["updated_at_utc"] = now_iso
                for entry in job["cells"]:
                    if entry["status"] in ("PENDING", "CALIBRATING"):
                        entry["status"] = "CANCELLED"
            return deepcopy(job)

calibration_job_manager = CalibrationJobManager()
