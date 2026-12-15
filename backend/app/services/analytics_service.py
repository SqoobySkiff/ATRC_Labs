import csv
from datetime import date, datetime, time, timedelta, timezone
import io
import math
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.constants import PERCENT_SCALE, SENSOR_DEADZONE_MM
from app.core.exceptions import EntityNotFoundError
from app.models.analytics import UsageAggregate
from app.models.cell import Cell
from app.models.enums import CellPhysicalState, DiscrepancyStatus
from app.repositories.analytics_repository import AnalyticsRepository
from app.repositories.discrepancy_repository import DiscrepancyRepository
from app.repositories.journal_repository import JournalRepository
from app.repositories.rack_repository import CellRepository, RackRepository
from app.schemas.common import RequestContext
from app.services.rack_service import resolve_fsm_and_color

def _merge_intervals(intervals: list[tuple[datetime, datetime]]) -> list[tuple[datetime, datetime]]:
    if not intervals:
        return []
    ordered = sorted(intervals, key=lambda pair: pair[0])
    merged: list[tuple[datetime, datetime]] = [ordered[0]]
    for start, end in ordered[1:]:
        prev_start, prev_end = merged[-1]
        if start <= prev_end:
            merged[-1] = (prev_start, max(prev_end, end))
        else:
            merged.append((start, end))
    return merged

def _overlap_seconds(
    intervals_a: list[tuple[datetime, datetime]],
    intervals_b: list[tuple[datetime, datetime]],
) -> float:
    total = 0.0
    for a_start, a_end in intervals_a:
        for b_start, b_end in intervals_b:
            lo = max(a_start, b_start)
            hi = min(a_end, b_end)
            if hi > lo:
                total += (hi - lo).total_seconds()
    return total

def _sample_std_dev(values: list[float]) -> float:
    n = len(values)
    if n < 2:
        return 0.0
    mean_val = sum(values) / n
    variance = sum((v - mean_val) ** 2 for v in values) / (n - 1)
    return math.sqrt(variance)

class AnalyticsService:

    def __init__(self, session: Session) -> None:
        self._session = session
        self._analytics = AnalyticsRepository(session)
        self._racks = RackRepository(session)
        self._cells = CellRepository(session)
        self._discrepancies = DiscrepancyRepository(session)
        self._journals = JournalRepository(session)

    def compute_cell_window_metrics(
        self,
        cell: Cell,
        window_start: datetime,
        window_end: datetime,
    ) -> dict:
        window_sec = max(1.0, (window_end - window_start).total_seconds())
        prev_tr = self._analytics.get_last_transition_before(cell.id, window_start)
        transitions = self._analytics.list_transitions_in_window(cell.id, window_start, window_end)
        readings = self._analytics.list_readings_in_window(cell.id, window_start, window_end)
        bookings = self._analytics.list_bookings_in_window(cell.id, window_start, window_end)
        disc_count = self._analytics.count_discrepancies_in_window(cell.id, window_start, window_end)

        if prev_tr is not None:
            is_occupied = prev_tr.to_state == CellPhysicalState.OCCUPIED.value
        elif transitions:
            is_occupied = transitions[0].from_state == CellPhysicalState.OCCUPIED.value
        elif readings:
            is_occupied = readings[0].is_present
        else:
            is_occupied = (
                cell.physical_state == CellPhysicalState.OCCUPIED.value
                and cell.updated_at <= window_end
            )

        occupied_intervals: list[tuple[datetime, datetime]] = []
        cursor = window_start
        turnover_count = 0

        for tr in transitions:
            if is_occupied and tr.occurred_at > cursor:
                occupied_intervals.append((cursor, tr.occurred_at))
            if (
                tr.from_state == CellPhysicalState.EMPTY.value
                and tr.to_state == CellPhysicalState.OCCUPIED.value
            ):
                turnover_count += 1
            is_occupied = tr.to_state == CellPhysicalState.OCCUPIED.value
            cursor = tr.occurred_at

        if is_occupied and window_end > cursor:
            occupied_intervals.append((cursor, window_end))

        merged_occupied = _merge_intervals(occupied_intervals)
        total_occupied_sec = sum((end - start).total_seconds() for start, end in merged_occupied)
        occupancy_rate_pct = round(
            min(PERCENT_SCALE, (total_occupied_sec / window_sec) * PERCENT_SCALE),
            2,
        )

        booked_intervals = _merge_intervals(
            [
                (max(b.start_time, window_start), min(b.end_time, window_end))
                for b in bookings
                if min(b.end_time, window_end) > max(b.start_time, window_start)
            ]
        )
        total_booked_sec = sum((end - start).total_seconds() for start, end in booked_intervals)
        if total_booked_sec > 0:
            booked_and_occupied_sec = _overlap_seconds(booked_intervals, merged_occupied)
            idle_sec = max(0.0, total_booked_sec - booked_and_occupied_sec)
            idle_booking_ratio_pct = round(
                min(PERCENT_SCALE, (idle_sec / total_booked_sec) * PERCENT_SCALE),
                2,
            )
        else:
            idle_booking_ratio_pct = 0.0

        usable_height = max(1, cell.baseline_mm - SENSOR_DEADZONE_MM)
        occupied_heights = [r.estimated_height_mm for r in readings if r.is_present]
        if not occupied_heights:
            occupied_heights = [
                tr.derived_height_mm
                for tr in transitions
                if tr.to_state == CellPhysicalState.OCCUPIED.value
            ]
        if occupied_heights:
            ratios = [min(1.0, max(0.0, h / float(usable_height))) for h in occupied_heights]
            space_utilization_pct = round((sum(ratios) / len(ratios)) * PERCENT_SCALE, 2)
        else:
            space_utilization_pct = 0.0

        avg_duration_sec = (
            int(round(total_occupied_sec / len(merged_occupied))) if merged_occupied else 0
        )

        return {
            "occupancy_rate_pct": occupancy_rate_pct,
            "idle_booking_ratio_pct": idle_booking_ratio_pct,
            "space_utilization_pct": space_utilization_pct,
            "turnover_count": turnover_count,
            "avg_duration_sec": avg_duration_sec,
            "discrepancy_count": disc_count,
        }

    def recompute_aggregates(
        self,
        period_date: date,
        rack_id: UUID | None = None,
        include_hourly: bool = True,
    ) -> list[UsageAggregate]:
        if rack_id is not None:
            rack = self._racks.get_with_cells(rack_id)
            if rack is None:
                raise EntityNotFoundError(detail=str(rack_id))
            cells = list(rack.cells)
        else:
            cells = []
            for r in self._racks.list_all_racks():
                cells.extend(self._cells.list_by_rack(r.id))

        day_start = datetime.combine(period_date, time.min, tzinfo=timezone.utc)
        day_end = day_start + timedelta(days=1)

        results: list[UsageAggregate] = []
        for cell in cells:
            daily_metrics = self.compute_cell_window_metrics(cell, day_start, day_end)
            results.append(self._analytics.upsert_aggregate(cell.id, period_date, None, daily_metrics))

            if include_hourly:
                for hour in range(24):
                    h_start = day_start + timedelta(hours=hour)
                    h_end = h_start + timedelta(hours=1)
                    h_metrics = self.compute_cell_window_metrics(cell, h_start, h_end)
                    if (
                        h_metrics["occupancy_rate_pct"] > 0
                        or h_metrics["turnover_count"] > 0
                        or h_metrics["idle_booking_ratio_pct"] > 0
                        or h_metrics["discrepancy_count"] > 0
                    ):
                        results.append(
                            self._analytics.upsert_aggregate(cell.id, period_date, hour, h_metrics)
                        )

        self._analytics.commit_changes()
        return results

    def get_rack_summary(self, rack_id: UUID, lookback_days: int = 7) -> dict:
        rack = self._racks.get_with_cells(rack_id)
        if rack is None:
            raise EntityNotFoundError(detail=str(rack_id))

        now_utc = datetime.now(timezone.utc)
        window_start = now_utc - timedelta(days=lookback_days)

        state_counts = {"occupied": 0, "free": 0, "reserved": 0, "anomaly": 0}
        cell_metrics_list: list[dict] = []
        signal_health: list[dict] = []

        for cell in rack.cells:
            fsm_state, _color = resolve_fsm_and_color(cell.physical_state, cell.logical_status)
            if fsm_state.startswith("ANOMALY"):
                state_counts["anomaly"] += 1
            elif fsm_state == "FREE_EMPTY":
                state_counts["free"] += 1
            elif fsm_state == "RESERVED_EMPTY":
                state_counts["reserved"] += 1
            else:
                state_counts["occupied"] += 1

            metrics = self.compute_cell_window_metrics(cell, window_start, now_utc)
            cell_metrics_list.append(metrics)

            readings = self._analytics.list_readings_in_window(cell.id, window_start, now_utc)
            distances = [float(r.distance_mm) for r in readings]
            empty_distances = [float(r.distance_mm) for r in readings if not r.is_present]
            recent_empty = empty_distances[-25:]
            stationary_distances = (
                recent_empty
                if len(recent_empty) >= 2
                else (empty_distances if len(empty_distances) >= 2 else distances)
            )
            qualities = [float(r.signal_quality) for r in readings if r.signal_quality is not None]

            mean_dist = round(sum(distances) / len(distances), 2) if distances else None
            sigma_dist = round(_sample_std_dev(stationary_distances), 2)
            mean_quality = round(sum(qualities) / len(qualities), 3) if qualities else None
            baseline_drift = (
                round((sum(recent_empty) / len(recent_empty)) - cell.baseline_mm, 2)
                if recent_empty
                else 0.0
            )
            if abs(baseline_drift) > 15.0:
                health_status = "DRIFT_WARNING"
            elif sigma_dist > 12.0:
                health_status = "NOISY"
            else:
                health_status = "HEALTHY"

            signal_health.append(
                {
                    "cell_id": cell.id,
                    "cell_code": cell.cell_code,
                    "samples_count": len(readings),
                    "mean_distance_mm": mean_dist,
                    "std_dev_mm": sigma_dist,
                    "baseline_drift_mm": baseline_drift,
                    "mean_signal_quality": mean_quality,
                    "health_status": health_status,
                }
            )

        n_cells = max(1, len(cell_metrics_list))
        avg_occ = round(sum(m["occupancy_rate_pct"] for m in cell_metrics_list) / n_cells, 2)
        avg_idle = round(sum(m["idle_booking_ratio_pct"] for m in cell_metrics_list) / n_cells, 2)
        avg_space = round(sum(m["space_utilization_pct"] for m in cell_metrics_list) / n_cells, 2)
        total_turnover = sum(m["turnover_count"] for m in cell_metrics_list)

        open_discs = self._discrepancies.list_filtered(
            rack_id=rack.id,
            status=DiscrepancyStatus.OPEN.value,
            limit=500,
        )
        by_rule: dict[str, int] = {}
        by_severity: dict[str, int] = {}
        for d in open_discs:
            by_rule[d.rule_code] = by_rule.get(d.rule_code, 0) + 1
            by_severity[d.severity] = by_severity.get(d.severity, 0) + 1

        return {
            "rack_id": rack.id,
            "rack_code": rack.code,
            "lookback_days": lookback_days,
            "total_cells": len(rack.cells),
            "occupied_cells": state_counts["occupied"],
            "free_cells": state_counts["free"],
            "reserved_cells": state_counts["reserved"],
            "anomaly_cells": state_counts["anomaly"],
            "avg_occupancy_rate_pct": avg_occ,
            "avg_idle_booking_ratio_pct": avg_idle,
            "avg_space_utilization_pct": avg_space,
            "total_turnover_count": total_turnover,
            "open_discrepancies_total": len(open_discs),
            "discrepancies_by_rule": by_rule,
            "discrepancies_by_severity": by_severity,
            "sensor_health": signal_health,
        }

    def export_aggregates_csv(
        self,
        ctx: RequestContext,
        cell_id: UUID | None = None,
        period_date: date | None = None,
        limit: int = 500,
    ) -> str:
        rows = self._journals.list_usage_aggregates(
            cell_id=cell_id,
            period_date=period_date,
            limit=limit,
        )
        buf = io.StringIO()
        delimiter = ";" if ctx.locale == "uk" else ","
        writer = csv.writer(buf, delimiter=delimiter)
        if ctx.locale == "uk":
            writer.writerow(
                [
                    "ID",
                    "ID комірки",
                    "Дата",
                    "Година (UTC)",
                    "Зайнятість (%)",
                    "Простій бронювань (%)",
                    "Використання висоти (%)",
                    "Оборотність",
                    "Сер. тривалість (с)",
                    "Розбіжності",
                ]
            )
        else:
            writer.writerow(
                [
                    "ID",
                    "Cell ID",
                    "Period Date",
                    "Hour (UTC)",
                    "Occupancy Rate (%)",
                    "Idle Booking Ratio (%)",
                    "Space Utilization (%)",
                    "Turnover Count",
                    "Avg Duration (sec)",
                    "Discrepancies",
                ]
            )
        for r in rows:
            writer.writerow(
                [
                    str(r.id),
                    str(r.cell_id),
                    r.period_date.isoformat(),
                    "" if r.period_hour is None else str(r.period_hour),
                    f"{r.occupancy_rate_pct:.2f}",
                    f"{r.idle_booking_ratio_pct:.2f}",
                    f"{r.space_utilization_pct:.2f}",
                    str(r.turnover_count),
                    str(r.avg_duration_sec),
                    str(r.discrepancy_count),
                ]
            )
        return "\ufeff" + buf.getvalue()
