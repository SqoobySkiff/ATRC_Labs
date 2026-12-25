from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import EntityNotFoundError, ValidationRuleError
from app.models.administration import CalibrationLog
from app.models.enums import AuditActionType, CellPhysicalState, IngestionMode
from app.models.rack import Rack
from app.models.telemetry import StateTransition, TelemetryReading
from app.repositories.booking_repository import BookingRepository
from app.repositories.journal_repository import SettingsRepository
from app.repositories.rack_repository import CellRepository, RackRepository
from app.repositories.telemetry_repository import TelemetryRepository
from app.schemas.telemetry import (
    DeviceCalibrationRequest,
    DeviceCalibrationResponse,
    DeviceCellConfigOut,
    DeviceConfigResponse,
    TelemetryBatchRequest,
    TelemetryBatchResponse,
    TelemetryStreamRequest,
)
from app.services.calibration_job_manager import calibration_job_manager
from app.services.discrepancy_service import DiscrepancyService
from app.services.rack_service import resolve_fsm_and_color
from app.services.ws_manager import ws_manager

MAX_STREAM_CLOCK_SKEW_SEC = 300

class TelemetryService:

    def __init__(self, session: Session) -> None:
        self._racks = RackRepository(session)
        self._cells = CellRepository(session)
        self._bookings = BookingRepository(session)
        self._settings = SettingsRepository(session)
        self._telemetry = TelemetryRepository(session)
        self._session = session

    def _apply_rack_metadata(
        self,
        rack: Rack,
        firmware_version: str | None = None,
        ble_mac_address: str | None = None,
    ) -> None:
        rack.last_seen_at = datetime.now(timezone.utc)
        if firmware_version:
            rack.firmware_version = firmware_version.strip()
        if ble_mac_address:
            normalized_mac = ble_mac_address.strip().upper()
            existing_owner = self._session.scalar(
                select(Rack).where(Rack.ble_mac_address == normalized_mac)
            )
            if existing_owner is None or existing_owner.id == rack.id:
                rack.ble_mac_address = normalized_mac

    def get_device_config(
        self,
        authenticated_rack: Rack,
        firmware_version: str | None = None,
        ble_mac_address: str | None = None,
    ) -> DeviceConfigResponse:
        now_utc = datetime.now(timezone.utc)
        self._apply_rack_metadata(
            authenticated_rack,
            firmware_version=firmware_version,
            ble_mac_address=ble_mac_address,
        )
        cells = sorted(self._cells.list_by_rack(authenticated_rack.id), key=lambda c: c.sensor_code)
        self._telemetry.commit_changes(authenticated_rack)
        return DeviceConfigResponse(
            rack_code=authenticated_rack.code,
            rack_name=authenticated_rack.name,
            rows_count=authenticated_rack.rows_count,
            cols_count=authenticated_rack.cols_count,
            firmware_version=authenticated_rack.firmware_version,
            server_time_utc=now_utc.isoformat().replace("+00:00", "Z"),
            cells=[
                DeviceCellConfigOut(
                    cell_code=cell.sensor_code,
                    row_index=cell.row_index,
                    col_index=cell.col_index,
                    baseline_mm=cell.baseline_mm,
                    threshold_delta_mm=cell.threshold_delta_mm,
                    hysteresis_mm=cell.hysteresis_mm,
                    debounce_ms=cell.debounce_ms,
                    physical_state=cell.physical_state,
                    logical_status=cell.logical_status,
                )
                for cell in cells
            ],
        )

    async def ingest_device_calibration(
        self,
        authenticated_rack: Rack,
        payload: DeviceCalibrationRequest,
    ) -> DeviceCalibrationResponse:
        if payload.rack_id != authenticated_rack.code:
            raise ValidationRuleError(detail="rack_id mismatch with X-Device-Token")

        cell = self._cells.get_by_rack_and_sensor_code(authenticated_rack.id, payload.cell_code)
        if cell is None:
            cell = self._cells.get_by_rack_and_code(authenticated_rack.id, payload.cell_code)
        if cell is None:
            raise EntityNotFoundError(detail=f"{authenticated_rack.code}/{payload.cell_code}")

        prev_baseline = cell.baseline_mm
        cell.baseline_mm = payload.baseline_mm
        cell.max_height_mm = payload.baseline_mm
        cell.threshold_delta_mm = payload.threshold_delta_mm
        cell.hysteresis_mm = payload.hysteresis_mm
        cell.debounce_ms = payload.debounce_ms

        self._apply_rack_metadata(
            authenticated_rack,
            firmware_version=payload.firmware_version,
            ble_mac_address=payload.ble_mac_address,
        )

        log_entry = CalibrationLog(
            cell_id=cell.id,
            performed_by_id=None,
            prev_baseline_mm=prev_baseline,
            new_baseline_mm=payload.baseline_mm,
            threshold_delta_mm=payload.threshold_delta_mm,
            hysteresis_mm=payload.hysteresis_mm,
            debounce_ms=payload.debounce_ms,
            sample_sigma_mm=payload.sample_sigma_mm,
            source=payload.source,
        )
        self._session.add(log_entry)
        self._settings.record_audit_event(
            action_type=AuditActionType.CELL_CALIBRATED.value,
            target_entity=f"cell:{authenticated_rack.code}/{cell.cell_code}",
            actor_user_id=None,
            details_json={
                "prev_baseline_mm": prev_baseline,
                "new_baseline_mm": payload.baseline_mm,
                "source": payload.source,
                "sample_sigma_mm": payload.sample_sigma_mm,
            },
        )
        self._telemetry.commit_changes(log_entry)

        fsm_state, ui_color = resolve_fsm_and_color(cell.physical_state, cell.logical_status)
        await ws_manager.broadcast(
            [str(authenticated_rack.id), authenticated_rack.code],
            {
                "event": "CELL_CALIBRATED",
                "rack_code": authenticated_rack.code,
                "cell_code": cell.cell_code,
                "sensor_code": cell.sensor_code,
                "prev_baseline_mm": prev_baseline,
                "new_baseline_mm": cell.baseline_mm,
                "sample_sigma_mm": payload.sample_sigma_mm,
                "source": payload.source,
                "fsm_state": fsm_state,
                "ui_color": ui_color,
                "calibrated_at": log_entry.calibrated_at.isoformat().replace("+00:00", "Z"),
            },
        )
        updated_job = calibration_job_manager.record_cell_result(
            rack_id=str(authenticated_rack.id),
            sensor_code=cell.sensor_code,
            prev_baseline_mm=prev_baseline,
            new_baseline_mm=cell.baseline_mm,
            sample_sigma_mm=payload.sample_sigma_mm,
            success=True,
        )
        if updated_job is not None:
            await ws_manager.broadcast(
                [str(authenticated_rack.id), authenticated_rack.code],
                {
                    "event": "CALIBRATION_JOB_UPDATED",
                    "rack_code": authenticated_rack.code,
                    "job": updated_job,
                },
            )
        return DeviceCalibrationResponse(
            rack_code=authenticated_rack.code,
            cell_code=cell.cell_code,
            prev_baseline_mm=prev_baseline,
            new_baseline_mm=log_entry.new_baseline_mm,
            threshold_delta_mm=log_entry.threshold_delta_mm,
            hysteresis_mm=log_entry.hysteresis_mm,
            debounce_ms=log_entry.debounce_ms,
            sample_sigma_mm=log_entry.sample_sigma_mm,
            source=log_entry.source,
            calibrated_at=log_entry.calibrated_at.isoformat().replace("+00:00", "Z"),
        )

    async def ingest_stream(
        self,
        authenticated_rack: Rack,
        payload: TelemetryStreamRequest,
    ) -> tuple[TelemetryReading, str, bool, str]:
        if payload.rack_id != authenticated_rack.code:
            raise ValidationRuleError(detail="rack_id mismatch with X-Device-Token")

        cell = self._cells.get_by_rack_and_sensor_code(authenticated_rack.id, payload.cell_code)
        if cell is None:
            cell = self._cells.get_by_rack_and_code(authenticated_rack.id, payload.cell_code)
        if cell is None:
            raise EntityNotFoundError(detail=f"{authenticated_rack.code}/{payload.cell_code}")

        server_now = datetime.now(timezone.utc)
        if payload.recorded_at is None or abs((server_now - payload.recorded_at).total_seconds()) > MAX_STREAM_CLOCK_SKEW_SEC:
            recorded_at = server_now
        else:
            recorded_at = payload.recorded_at
        if payload.sensor_error:
            new_physical_state = CellPhysicalState.SENSOR_ERROR.value
            effective_is_present = False
            estimated_height = 0
        else:
            effective_is_present = payload.is_present
            new_physical_state = (
                CellPhysicalState.OCCUPIED.value if effective_is_present else CellPhysicalState.EMPTY.value
            )
            estimated_height = max(0, cell.baseline_mm - payload.distance_mm)

        prev_state = cell.physical_state
        prev_distance = cell.last_distance_mm if cell.last_distance_mm is not None else cell.baseline_mm

        reading = TelemetryReading(
            cell_id=cell.id,
            ingestion_mode=IngestionMode.STREAM.value,
            distance_mm=payload.distance_mm,
            baseline_mm=cell.baseline_mm,
            estimated_height_mm=estimated_height,
            is_present=effective_is_present,
            sigma_mm=payload.sigma_mm,
            signal_quality=payload.signal_quality,
            recorded_at=recorded_at,
        )
        self._session.add(reading)

        transition_recorded = False
        valid_transition_states = (
            CellPhysicalState.EMPTY.value,
            CellPhysicalState.OCCUPIED.value,
        )
        if (
            prev_state != new_physical_state
            and prev_state in valid_transition_states
            and new_physical_state in valid_transition_states
        ):
            active_booking = self._bookings.get_active_booking_for_cell(cell.id, recorded_at)
            transition = StateTransition(
                cell_id=cell.id,
                matched_booking_id=active_booking.id if active_booking else None,
                from_state=prev_state,
                to_state=new_physical_state,
                prev_distance_mm=prev_distance,
                new_distance_mm=payload.distance_mm,
                derived_height_mm=estimated_height,
                stabilization_ms=cell.debounce_ms,
                occurred_at=recorded_at,
            )
            self._session.add(transition)
            transition_recorded = True

        cell.last_distance_mm = payload.distance_mm if not payload.sensor_error else None
        cell.physical_state = new_physical_state
        authenticated_rack.last_seen_at = datetime.now(timezone.utc)
        self._telemetry.commit_changes(reading)

        fsm_state, ui_color = resolve_fsm_and_color(cell.physical_state, cell.logical_status)
        rack_keys = [str(authenticated_rack.id), authenticated_rack.code]
        await ws_manager.broadcast(
            rack_keys,
            {
                "event": "CELL_DISTANCE_UPDATED",
                "rack_code": authenticated_rack.code,
                "cell_code": cell.cell_code,
                "sensor_code": cell.sensor_code,
                "distance_mm": payload.distance_mm,
                "estimated_height_mm": estimated_height,
                "physical_state": cell.physical_state,
                "logical_status": cell.logical_status,
                "fsm_state": fsm_state,
                "ui_color": ui_color,
                "recorded_at": recorded_at.isoformat(),
            },
        )
        if transition_recorded:
            await ws_manager.broadcast(
                rack_keys,
                {
                    "event": "TRANSITION_OCCURRED",
                    "rack_code": authenticated_rack.code,
                    "cell_code": cell.cell_code,
                    "sensor_code": cell.sensor_code,
                    "from_state": prev_state,
                    "to_state": new_physical_state,
                    "derived_height_mm": estimated_height,
                    "occurred_at": recorded_at.isoformat(),
                },
            )
        await DiscrepancyService(self._session).evaluate_cell_realtime(
            rack=authenticated_rack,
            cell=cell,
            recorded_at=recorded_at,
        )
        return reading, cell.cell_code, transition_recorded, cell.physical_state

    async def ingest_batch(
        self,
        authenticated_rack: Rack,
        payload: TelemetryBatchRequest,
    ) -> TelemetryBatchResponse:
        if payload.rack_id != authenticated_rack.code:
            raise ValidationRuleError(detail="rack_id mismatch with X-Device-Token")

        cells = self._cells.list_by_rack(authenticated_rack.id)
        cell_map = {cell.sensor_code: cell for cell in cells}

        reading_rows: list[dict] = []
        latest_reading_by_cell: dict[str, tuple[datetime, int, bool]] = {}
        for item in payload.readings:
            cell = cell_map.get(item.cell_code)
            if cell is None:
                raise EntityNotFoundError(detail=f"{authenticated_rack.code}/{item.cell_code}")
            reading_rows.append(
                {
                    "cell_id": cell.id,
                    "ingestion_mode": IngestionMode.BATCH.value,
                    "distance_mm": item.distance_mm,
                    "baseline_mm": item.baseline_mm,
                    "estimated_height_mm": max(0, item.baseline_mm - item.distance_mm),
                    "is_present": item.is_present,
                    "sigma_mm": None,
                    "signal_quality": item.signal_quality,
                    "recorded_at": item.timestamp,
                }
            )
            prev = latest_reading_by_cell.get(item.cell_code)
            if prev is None or item.timestamp > prev[0]:
                latest_reading_by_cell[item.cell_code] = (
                    item.timestamp,
                    item.distance_mm,
                    item.is_present,
                )

        transition_rows: list[dict] = []
        for tr in payload.transitions:
            cell = cell_map.get(tr.cell_code)
            if cell is None:
                raise EntityNotFoundError(detail=f"{authenticated_rack.code}/{tr.cell_code}")
            active_booking = self._bookings.get_active_booking_for_cell(cell.id, tr.occurred_at)
            transition_rows.append(
                {
                    "cell_id": cell.id,
                    "matched_booking_id": active_booking.id if active_booking else None,
                    "from_state": tr.from_state,
                    "to_state": tr.to_state,
                    "prev_distance_mm": tr.prev_distance_mm,
                    "new_distance_mm": tr.new_distance_mm,
                    "derived_height_mm": max(0, cell.baseline_mm - tr.new_distance_mm),
                    "stabilization_ms": tr.stabilization_ms,
                    "occurred_at": tr.occurred_at,
                }
            )

        ins_readings, dup_readings = self._telemetry.insert_readings_idempotent(reading_rows)
        ins_trans, dup_trans = self._telemetry.insert_transitions_idempotent(transition_rows)

        for cell_code, (_, dist_mm, is_present) in latest_reading_by_cell.items():
            cell = cell_map[cell_code]
            cell.last_distance_mm = dist_mm
            cell.physical_state = (
                CellPhysicalState.OCCUPIED.value if is_present else CellPhysicalState.EMPTY.value
            )

        authenticated_rack.firmware_version = payload.firmware_version
        authenticated_rack.last_seen_at = datetime.now(timezone.utc)
        self._telemetry.commit_changes()

        return TelemetryBatchResponse(
            rack_code=authenticated_rack.code,
            inserted_readings=ins_readings,
            deduplicated_readings=dup_readings,
            inserted_transitions=ins_trans,
            deduplicated_transitions=dup_trans,
        )
