from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.constants import (
    DEFAULT_CONFIRMED_EMPTY_SEC,
    DEFAULT_NEIGHBOR_WINDOW_SEC,
    DEFAULT_NO_SHOW_MINUTES,
    DEFAULT_OVERSTAY_GRACE_SEC,
    DEFAULT_UNBOOKED_SEC,
)
from app.core.exceptions import EntityNotFoundError, ValidationRuleError
from app.models.booking import Booking
from app.models.cell import Cell
from app.models.discrepancy import Discrepancy
from app.models.enums import (
    AuditActionType,
    BookingStatus,
    CellLogicalStatus,
    CellPhysicalState,
    DiscrepancyRuleCode,
    DiscrepancySeverity,
    DiscrepancyStatus,
    PlacementEventType,
)
from app.models.rack import Rack
from app.models.telemetry import StateTransition
from app.models.user import User
from app.repositories.booking_repository import BookingRepository
from app.repositories.discrepancy_repository import DiscrepancyRepository
from app.repositories.journal_repository import SettingsRepository
from app.repositories.rack_repository import CellRepository, RackRepository
from app.services.diagnostic_service import DiagnosticService
from app.services.ws_manager import ws_manager

class DiscrepancyService:

    def __init__(self, session: Session) -> None:
        self._session = session
        self._discrepancies = DiscrepancyRepository(session)
        self._racks = RackRepository(session)
        self._cells = CellRepository(session)
        self._bookings = BookingRepository(session)
        self._settings = SettingsRepository(session)
        self._diagnostics = DiagnosticService()

    def _load_thresholds(self) -> dict[str, int]:
        setting = self._settings.get_by_key("discrepancy.default_grace_sec")
        raw = setting.value_json if setting and isinstance(setting.value_json, dict) else {}
        return {
            "confirmed_empty_sec": int(raw.get("confirmed_empty_sec", DEFAULT_CONFIRMED_EMPTY_SEC)),
            "unbooked_sec": int(raw.get("unbooked_sec", DEFAULT_UNBOOKED_SEC)),
            "neighbor_window_sec": int(raw.get("neighbor_window_sec", DEFAULT_NEIGHBOR_WINDOW_SEC)),
            "no_show_min": int(raw.get("no_show_min", DEFAULT_NO_SHOW_MINUTES)),
            "overstay_grace_sec": int(raw.get("overstay_grace_sec", DEFAULT_OVERSTAY_GRACE_SEC)),
        }

    def list_discrepancies(
        self,
        cell_id: UUID | None = None,
        rack_id: UUID | None = None,
        status: str | None = None,
        severity: str | None = None,
        rule_code: str | None = None,
        limit: int = 100,
    ) -> list[Discrepancy]:
        return self._discrepancies.list_filtered(
            cell_id=cell_id,
            rack_id=rack_id,
            status=status,
            severity=severity,
            rule_code=rule_code,
            limit=limit,
        )

    def get_discrepancy(self, discrepancy_id: UUID) -> Discrepancy:
        disc = self._discrepancies.get_by_id(discrepancy_id)
        if disc is None:
            raise EntityNotFoundError(detail=str(discrepancy_id))
        return disc

    def _upsert_discrepancy(
        self,
        cell: Cell,
        rule_code: str,
        severity: str,
        context_snapshot: dict,
        booking_id: UUID | None = None,
    ) -> tuple[Discrepancy, bool]:
        existing = self._discrepancies.find_open_by_cell_and_rule(cell.id, rule_code)
        safe_ctx = DiagnosticService.sanitize_context(context_snapshot)
        if existing is not None:
            existing.context_snapshot = safe_ctx
            existing.severity = severity
            if booking_id is not None:
                existing.booking_id = booking_id
            return existing, False

        diag = self._diagnostics.diagnose(rule_code, safe_ctx)
        disc = Discrepancy(
            cell_id=cell.id,
            booking_id=booking_id,
            rule_code=rule_code,
            severity=severity,
            status=DiscrepancyStatus.OPEN.value,
            context_snapshot=safe_ctx,
            llm_root_cause=diag.root_cause,
            llm_confidence=diag.confidence,
            llm_explanation_uk=diag.explanation_uk,
            llm_recommendation_uk=diag.recommendation_uk,
            llm_suggested_fix=diag.suggested_fix,
        )
        self._session.add(disc)
        self._session.flush()
        return disc, True

    def _is_steady_dimension_mismatch(
        self,
        cell: Cell,
        expected_height_mm: int,
        height_tolerance_mm: int,
        last_tr: StateTransition | None,
        now_utc: datetime,
    ) -> bool:
        if last_tr is not None and last_tr.to_state == CellPhysicalState.OCCUPIED.value:
            elapsed = (now_utc - last_tr.occurred_at).total_seconds()
            if 0 <= elapsed < 5:
                return False
        recent = self._discrepancies.get_recent_readings(cell.id, limit=3)
        if not recent:
            return True
        if len(recent) < 2:
            return False
        if not all(r.is_present for r in recent):
            return False
        distances = [r.distance_mm for r in recent]
        if max(distances) - min(distances) > 10:
            return False
        return all(
            abs(r.estimated_height_mm - expected_height_mm) > height_tolerance_mm
            for r in recent
        )

    def _evaluate_cell_rules(
        self,
        rack: Rack,
        cell: Cell,
        bookings_by_cell: dict[UUID, list[Booking]],
        thresholds: dict[str, int],
        now_utc: datetime,
    ) -> list[tuple[Discrepancy, bool]]:
        findings: list[tuple[Discrepancy, bool]] = []
        if cell.physical_state == CellPhysicalState.CALIBRATING.value:
            return findings

        cell_bookings = bookings_by_cell.get(cell.id, [])
        active_booking: Booking | None = None
        overstayed_booking: Booking | None = None
        for b in cell_bookings:
            if b.start_time <= now_utc <= b.end_time:
                active_booking = b
                break
            if b.end_time < now_utc:
                overstayed_booking = b

        last_tr = self._discrepancies.get_latest_transition(cell.id)
        est_height = (
            max(0, cell.baseline_mm - cell.last_distance_mm)
            if cell.last_distance_mm is not None
            else 0
        )

        if active_booking is not None:
            item = active_booking.item
            if (
                cell.physical_state == CellPhysicalState.OCCUPIED.value
                and item is not None
                and abs(est_height - item.expected_height_mm) > item.height_tolerance_mm
                and self._is_steady_dimension_mismatch(
                    cell=cell,
                    expected_height_mm=item.expected_height_mm,
                    height_tolerance_mm=item.height_tolerance_mm,
                    last_tr=last_tr,
                    now_utc=now_utc,
                )
            ):
                dev_mm = abs(est_height - item.expected_height_mm)
                sev = (
                    DiscrepancySeverity.HIGH.value
                    if dev_mm > item.height_tolerance_mm * 2
                    else DiscrepancySeverity.MEDIUM.value
                )
                findings.append(
                    self._upsert_discrepancy(
                        cell=cell,
                        booking_id=active_booking.id,
                        rule_code=DiscrepancyRuleCode.DISC_06_DIMENSION_MISMATCH.value,
                        severity=sev,
                        context_snapshot={
                            "rack_code": rack.code,
                            "cell_id": str(cell.id),
                            "cell_code": cell.cell_code,
                            "booking_id": str(active_booking.id),
                            "booked_by_label": active_booking.booked_by_label,
                            "item_sku": item.sku,
                            "expected_height_mm": item.expected_height_mm,
                            "height_tolerance_mm": item.height_tolerance_mm,
                            "estimated_height_mm": est_height,
                            "deviation_mm": dev_mm,
                        },
                    )
                )

            if cell.physical_state == CellPhysicalState.EMPTY.value:
                neighbors = self._discrepancies.list_adjacent_cells(rack.id, cell.row_index, cell.col_index)
                swap_detected = False
                for nb in neighbors:
                    nb_has_booking = any(
                        b.start_time <= now_utc <= b.end_time for b in bookings_by_cell.get(nb.id, [])
                    )
                    if nb.physical_state == CellPhysicalState.OCCUPIED.value and not nb_has_booking:
                        nb_tr = self._discrepancies.get_latest_transition(nb.id)
                        ref_event = self._discrepancies.get_latest_placement_event(active_booking.id)
                        ref_time = ref_event.created_at if ref_event else active_booking.start_time
                        nb_time = nb_tr.occurred_at if nb_tr else nb.updated_at
                        delta_sec = abs((nb_time - ref_time).total_seconds())
                        if delta_sec <= thresholds["neighbor_window_sec"]:
                            nb_height = (
                                max(0, nb.baseline_mm - nb.last_distance_mm)
                                if nb.last_distance_mm is not None
                                else 0
                            )
                            findings.append(
                                self._upsert_discrepancy(
                                    cell=cell,
                                    booking_id=active_booking.id,
                                    rule_code=DiscrepancyRuleCode.DISC_03_NEIGHBOR_SWAP.value,
                                    severity=DiscrepancySeverity.HIGH.value,
                                    context_snapshot={
                                        "rack_code": rack.code,
                                        "cell_id": str(cell.id),
                                        "cell_code": cell.cell_code,
                                        "booking_id": str(active_booking.id),
                                        "booked_by_label": active_booking.booked_by_label,
                                        "neighbor_cell_id": str(nb.id),
                                        "neighbor_cell_code": nb.cell_code,
                                        "neighbor_height_mm": nb_height,
                                        "expected_height_mm": item.expected_height_mm if item else 0,
                                        "height_tolerance_mm": item.height_tolerance_mm if item else 25,
                                        "time_delta_sec": round(delta_sec, 1),
                                    },
                                )
                            )
                            swap_detected = True
                            break

                if active_booking.status == BookingStatus.CONFIRMED.value:
                    placed_ev = self._discrepancies.get_latest_placement_event(
                        active_booking.id,
                        PlacementEventType.PLACEMENT_CONFIRMED.value,
                    )
                    removed_ev = self._discrepancies.get_latest_placement_event(
                        active_booking.id,
                        PlacementEventType.REMOVAL_CONFIRMED.value,
                    )
                    premature = (
                        last_tr is not None
                        and last_tr.from_state == CellPhysicalState.OCCUPIED.value
                        and last_tr.to_state == CellPhysicalState.EMPTY.value
                        and (placed_ev is None or last_tr.occurred_at >= placed_ev.created_at)
                        and (removed_ev is None or removed_ev.created_at < last_tr.occurred_at)
                    )
                    if premature:
                        findings.append(
                            self._upsert_discrepancy(
                                cell=cell,
                                booking_id=active_booking.id,
                                rule_code=DiscrepancyRuleCode.DISC_04_PREMATURE_REMOVAL.value,
                                severity=DiscrepancySeverity.HIGH.value,
                                context_snapshot={
                                    "rack_code": rack.code,
                                    "cell_id": str(cell.id),
                                    "cell_code": cell.cell_code,
                                    "booking_id": str(active_booking.id),
                                    "booked_by_label": active_booking.booked_by_label,
                                    "transition_occurred_at": last_tr.occurred_at.isoformat(),
                                },
                            )
                        )
                    elif not swap_detected:
                        confirm_ts = placed_ev.created_at if placed_ev else active_booking.created_at
                        elapsed_sec = (now_utc - confirm_ts).total_seconds()
                        if elapsed_sec >= thresholds["confirmed_empty_sec"]:
                            findings.append(
                                self._upsert_discrepancy(
                                    cell=cell,
                                    booking_id=active_booking.id,
                                    rule_code=DiscrepancyRuleCode.DISC_01_CONFIRMED_EMPTY.value,
                                    severity=DiscrepancySeverity.HIGH.value,
                                    context_snapshot={
                                        "rack_code": rack.code,
                                        "cell_id": str(cell.id),
                                        "cell_code": cell.cell_code,
                                        "booking_id": str(active_booking.id),
                                        "booked_by_label": active_booking.booked_by_label,
                                        "elapsed_sec": int(elapsed_sec),
                                    },
                                )
                            )
                elif active_booking.status == BookingStatus.ACTIVE.value and not swap_detected:
                    elapsed_min = (now_utc - active_booking.start_time).total_seconds() / 60.0
                    if elapsed_min >= thresholds["no_show_min"]:
                        findings.append(
                            self._upsert_discrepancy(
                                cell=cell,
                                booking_id=active_booking.id,
                                rule_code=DiscrepancyRuleCode.DISC_05_NO_SHOW.value,
                                severity=DiscrepancySeverity.LOW.value,
                                context_snapshot={
                                    "rack_code": rack.code,
                                    "cell_id": str(cell.id),
                                    "cell_code": cell.cell_code,
                                    "booking_id": str(active_booking.id),
                                    "booked_by_label": active_booking.booked_by_label,
                                    "elapsed_minutes": int(elapsed_min),
                                },
                            )
                        )
        elif overstayed_booking is not None and cell.physical_state == CellPhysicalState.OCCUPIED.value:
            overstay_sec = (now_utc - overstayed_booking.end_time).total_seconds()
            if overstay_sec >= thresholds["overstay_grace_sec"]:
                cell.logical_status = CellLogicalStatus.RESERVED_EXPIRED.value
                findings.append(
                    self._upsert_discrepancy(
                        cell=cell,
                        booking_id=overstayed_booking.id,
                        rule_code=DiscrepancyRuleCode.DISC_07_OVERSTAY.value,
                        severity=DiscrepancySeverity.MEDIUM.value,
                        context_snapshot={
                            "rack_code": rack.code,
                            "cell_id": str(cell.id),
                            "cell_code": cell.cell_code,
                            "booking_id": str(overstayed_booking.id),
                            "booked_by_label": overstayed_booking.booked_by_label,
                            "overstay_minutes": max(1, int(overstay_sec // 60)),
                            "estimated_height_mm": est_height,
                        },
                    )
                )
        elif (
            cell.physical_state == CellPhysicalState.OCCUPIED.value
            and cell.logical_status == CellLogicalStatus.FREE.value
        ):
            occupied_since = last_tr.occurred_at if (last_tr and last_tr.to_state == CellPhysicalState.OCCUPIED.value) else cell.updated_at
            elapsed_sec = (now_utc - occupied_since).total_seconds()
            if elapsed_sec >= thresholds["unbooked_sec"]:
                findings.append(
                    self._upsert_discrepancy(
                        cell=cell,
                        booking_id=None,
                        rule_code=DiscrepancyRuleCode.DISC_02_UNBOOKED_OCCUPANCY.value,
                        severity=DiscrepancySeverity.MEDIUM.value,
                        context_snapshot={
                            "rack_code": rack.code,
                            "cell_id": str(cell.id),
                            "cell_code": cell.cell_code,
                            "estimated_height_mm": est_height,
                            "baseline_mm": cell.baseline_mm,
                            "elapsed_sec": int(elapsed_sec),
                        },
                    )
                )

        return findings

    async def evaluate_all(
        self,
        rack_id: UUID | None = None,
        reference_time: datetime | None = None,
    ) -> tuple[list[Discrepancy], list[Discrepancy], int]:
        now_utc = reference_time or datetime.now(timezone.utc)
        thresholds = self._load_thresholds()

        if rack_id is not None:
            rack = self._racks.get_with_cells(rack_id)
            if rack is None:
                raise EntityNotFoundError(detail=str(rack_id))
            racks = [rack]
        else:
            racks = [self._racks.get_with_cells(r.id) for r in self._racks.list_all_racks()]
            racks = [r for r in racks if r is not None]

        relevant_bookings = self._discrepancies.list_relevant_bookings(rack_id=rack_id)
        bookings_by_cell: dict[UUID, list[Booking]] = {}
        for booking in relevant_bookings:
            bookings_by_cell.setdefault(booking.cell_id, []).append(booking)

        created: list[Discrepancy] = []
        updated: list[Discrepancy] = []
        evaluated_cells = 0

        for rack in racks:
            for cell in rack.cells:
                evaluated_cells += 1
                results = self._evaluate_cell_rules(rack, cell, bookings_by_cell, thresholds, now_utc)
                for disc, is_new in results:
                    if is_new:
                        created.append(disc)
                    else:
                        updated.append(disc)

        self._discrepancies.commit_changes()

        for disc in created:
            cell = self._cells.get_by_id(disc.cell_id)
            if cell is None:
                continue
            rack = self._racks.get_by_id(cell.rack_id)
            if rack is None:
                continue
            await ws_manager.broadcast(
                [str(rack.id), rack.code],
                {
                    "event": "DISCREPANCY_DETECTED",
                    "discrepancy_id": str(disc.id),
                    "rack_code": rack.code,
                    "cell_code": cell.cell_code,
                    "rule_code": disc.rule_code,
                    "severity": disc.severity,
                    "llm_root_cause": disc.llm_root_cause,
                    "llm_explanation_uk": disc.llm_explanation_uk,
                },
            )

        return created, updated, evaluated_cells

    async def evaluate_cell_realtime(
        self,
        rack: Rack,
        cell: Cell,
        recorded_at: datetime,
    ) -> list[Discrepancy]:
        thresholds = self._load_thresholds()
        relevant_bookings = self._discrepancies.list_relevant_bookings(rack_id=rack.id)
        bookings_by_cell: dict[UUID, list[Booking]] = {}
        for booking in relevant_bookings:
            bookings_by_cell.setdefault(booking.cell_id, []).append(booking)

        target_cells = [cell]
        if cell.physical_state == CellPhysicalState.OCCUPIED.value:
            target_cells.extend(
                self._discrepancies.list_adjacent_cells(rack.id, cell.row_index, cell.col_index)
            )

        created: list[Discrepancy] = []
        for candidate in target_cells:
            results = self._evaluate_cell_rules(rack, candidate, bookings_by_cell, thresholds, recorded_at)
            for disc, is_new in results:
                if is_new:
                    created.append(disc)

        if created:
            self._discrepancies.commit_changes()
            for disc in created:
                c = self._cells.get_by_id(disc.cell_id)
                await ws_manager.broadcast(
                    [str(rack.id), rack.code],
                    {
                        "event": "DISCREPANCY_DETECTED",
                        "discrepancy_id": str(disc.id),
                        "rack_code": rack.code,
                        "cell_code": c.cell_code if c else cell.cell_code,
                        "rule_code": disc.rule_code,
                        "severity": disc.severity,
                        "llm_root_cause": disc.llm_root_cause,
                        "llm_explanation_uk": disc.llm_explanation_uk,
                    },
                )
        return created

    def rediagnose_discrepancy(self, discrepancy_id: UUID) -> tuple[Discrepancy, str]:
        disc = self.get_discrepancy(discrepancy_id)
        diag = self._diagnostics.diagnose(disc.rule_code, disc.context_snapshot or {})
        disc.llm_root_cause = diag.root_cause
        disc.llm_confidence = diag.confidence
        disc.llm_explanation_uk = diag.explanation_uk
        disc.llm_recommendation_uk = diag.recommendation_uk
        disc.llm_suggested_fix = diag.suggested_fix
        self._discrepancies.commit_changes(disc)
        return disc, diag.provider

    def _apply_suggested_action(self, disc: Discrepancy) -> str | None:
        fix = disc.llm_suggested_fix or {}
        action = str(fix.get("action", "")).upper()
        if not action:
            return None

        if action == "REASSIGN_BOOKING":
            booking_id_raw = fix.get("booking_id") or (str(disc.booking_id) if disc.booking_id else None)
            to_cell_id_raw = fix.get("to_cell_id")
            if not booking_id_raw or not to_cell_id_raw:
                return None
            booking = self._bookings.get_detailed(UUID(str(booking_id_raw)))
            to_cell = self._cells.get_by_id(UUID(str(to_cell_id_raw)))
            if booking is None or to_cell is None:
                return None
            old_cell = booking.cell
            booking.cell_id = to_cell.id
            if old_cell is not None:
                old_cell.logical_status = CellLogicalStatus.FREE.value
            to_cell.logical_status = (
                CellLogicalStatus.CONFIRMED_OCCUPIED.value
                if booking.status == BookingStatus.CONFIRMED.value
                else CellLogicalStatus.RESERVED_AWAITING.value
            )
            return f"REASSIGN_BOOKING:{old_cell.cell_code if old_cell else '?'}->{to_cell.cell_code}"

        if action == "MARK_NO_SHOW_EXPIRED" and disc.booking_id is not None:
            booking = self._bookings.get_detailed(disc.booking_id)
            if booking is not None:
                booking.status = BookingStatus.EXPIRED.value
                if booking.cell is not None:
                    booking.cell.logical_status = CellLogicalStatus.FREE.value
                return "MARK_NO_SHOW_EXPIRED"

        if action == "FORCE_CHECKOUT" and disc.booking_id is not None:
            booking = self._bookings.get_detailed(disc.booking_id)
            if booking is not None:
                booking.status = BookingStatus.COMPLETED.value
                if booking.cell is not None:
                    booking.cell.logical_status = CellLogicalStatus.FREE.value
                return "FORCE_CHECKOUT"

        if action == "EXTEND_BOOKING" and disc.booking_id is not None:
            booking = self._bookings.get_detailed(disc.booking_id)
            if booking is not None:
                extend_min = int(fix.get("extend_minutes", 60))
                booking.end_time = max(booking.end_time, datetime.now(timezone.utc)) + timedelta(minutes=extend_min)
                if booking.cell is not None:
                    booking.cell.logical_status = CellLogicalStatus.CONFIRMED_OCCUPIED.value
                return f"EXTEND_BOOKING:+{extend_min}m"

        return None

    def resolve_discrepancy(
        self,
        discrepancy_id: UUID,
        actor_user: User,
        target_status: str,
        apply_suggested_fix: bool = False,
        resolution_note: str | None = None,
    ) -> tuple[Discrepancy, str | None]:
        disc = self.get_discrepancy(discrepancy_id)
        if disc.status != DiscrepancyStatus.OPEN.value:
            raise ValidationRuleError(message_key="discrepancy_already_closed")

        applied_action: str | None = None
        if target_status == DiscrepancyStatus.RESOLVED.value and apply_suggested_fix:
            applied_action = self._apply_suggested_action(disc)

        disc.status = target_status
        disc.resolved_at = datetime.now(timezone.utc)
        disc.resolved_by_id = actor_user.id

        ctx = dict(disc.context_snapshot or {})
        if resolution_note:
            ctx["resolution_note"] = resolution_note
        if applied_action:
            ctx["applied_action"] = applied_action
        disc.context_snapshot = ctx

        audit_action = (
            AuditActionType.DISCREPANCY_RESOLVED.value
            if target_status == DiscrepancyStatus.RESOLVED.value
            else AuditActionType.DISCREPANCY_IGNORED.value
        )
        self._settings.record_audit_event(
            action_type=audit_action,
            target_entity=f"discrepancy:{disc.id}",
            actor_user_id=actor_user.id,
            details_json={
                "rule_code": disc.rule_code,
                "status": target_status,
                "applied_action": applied_action,
            },
        )
        self._discrepancies.commit_changes(disc)
        return disc, applied_action
