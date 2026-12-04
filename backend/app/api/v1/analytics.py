from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_request_context, require_roles
from app.db.session import get_db_session
from app.models.enums import UserRole
from app.models.user import User
from app.repositories.journal_repository import JournalRepository
from app.schemas.business import (
    AnalyticsRecomputeRequest,
    AnalyticsRecomputeResponse,
    CellSignalHealthOut,
    RackAnalyticsSummaryOut,
)
from app.schemas.common import RequestContext, build_length_out
from app.schemas.telemetry import UsageAggregateOut
from app.services.analytics_service import AnalyticsService

analytics_router = APIRouter(
    prefix="/analytics",
    tags=["Аналітика використання (Analytics)"],
)

@analytics_router.get(
    "/aggregates",
    response_model=list[UsageAggregateOut],
    summary="Читання агрегатів використання комірок",
)
def list_usage_aggregates(
    cell_id: UUID | None = Query(default=None),
    period_date: date | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    _user: User = Depends(get_current_user),
    session: Session = Depends(get_db_session),
) -> list[UsageAggregateOut]:
    rows = JournalRepository(session).list_usage_aggregates(
        cell_id=cell_id,
        period_date=period_date,
        limit=limit,
    )
    return [
        UsageAggregateOut(
            id=r.id,
            cell_id=r.cell_id,
            period_date=r.period_date,
            period_hour=r.period_hour,
            occupancy_rate_pct=r.occupancy_rate_pct,
            idle_booking_ratio_pct=r.idle_booking_ratio_pct,
            space_utilization_pct=r.space_utilization_pct,
            turnover_count=r.turnover_count,
            avg_duration_sec=r.avg_duration_sec,
            discrepancy_count=r.discrepancy_count,
        )
        for r in rows
    ]

@analytics_router.post(
    "/aggregates/recompute",
    response_model=AnalyticsRecomputeResponse,
    summary="Математичний перерахунок погодинних та добових агрегатів використання",
)
def recompute_usage_aggregates(
    payload: AnalyticsRecomputeRequest,
    _mgr: User = Depends(require_roles(UserRole.ADMIN.value, UserRole.LAB_MANAGER.value)),
    session: Session = Depends(get_db_session),
) -> AnalyticsRecomputeResponse:
    rows = AnalyticsService(session).recompute_aggregates(
        period_date=payload.period_date,
        rack_id=payload.rack_id,
        include_hourly=payload.include_hourly,
    )
    return AnalyticsRecomputeResponse(
        period_date=payload.period_date,
        computed_count=len(rows),
        aggregates=[
            UsageAggregateOut(
                id=r.id,
                cell_id=r.cell_id,
                period_date=r.period_date,
                period_hour=r.period_hour,
                occupancy_rate_pct=r.occupancy_rate_pct,
                idle_booking_ratio_pct=r.idle_booking_ratio_pct,
                space_utilization_pct=r.space_utilization_pct,
                turnover_count=r.turnover_count,
                avg_duration_sec=r.avg_duration_sec,
                discrepancy_count=r.discrepancy_count,
            )
            for r in rows
        ],
    )

@analytics_router.get(
    "/aggregates/export",
    summary="Експорт аналітичних агрегатів у CSV (UTF-8 BOM)",
)
def export_aggregates_csv(
    cell_id: UUID | None = Query(default=None),
    period_date: date | None = Query(default=None),
    limit: int = Query(default=500, ge=1, le=500),
    _user: User = Depends(get_current_user),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> Response:
    csv_body = AnalyticsService(session).export_aggregates_csv(
        ctx=ctx,
        cell_id=cell_id,
        period_date=period_date,
        limit=limit,
    )
    return Response(
        content=csv_body.encode("utf-8"),
        media_type="application/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="smartrack-analytics.csv"'},
    )

@analytics_router.get(
    "/racks/{rack_id}/summary",
    response_model=RackAnalyticsSummaryOut,
    summary="Зведені KPI стелажа, розбіжності та статистика стабільності датчиків",
)
def get_rack_analytics_summary(
    rack_id: UUID,
    lookback_days: int = Query(default=7, ge=1, le=365),
    _user: User = Depends(get_current_user),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> RackAnalyticsSummaryOut:
    summary = AnalyticsService(session).get_rack_summary(rack_id=rack_id, lookback_days=lookback_days)
    health_items = [
        CellSignalHealthOut(
            cell_id=h["cell_id"],
            cell_code=h["cell_code"],
            samples_count=h["samples_count"],
            mean_distance=(
                build_length_out(int(round(h["mean_distance_mm"])), ctx)
                if h["mean_distance_mm"] is not None
                else None
            ),
            std_dev_mm=h["std_dev_mm"],
            baseline_drift_mm=h["baseline_drift_mm"],
            mean_signal_quality=h["mean_signal_quality"],
            health_status=h["health_status"],
        )
        for h in summary["sensor_health"]
    ]
    return RackAnalyticsSummaryOut(
        rack_id=summary["rack_id"],
        rack_code=summary["rack_code"],
        lookback_days=summary["lookback_days"],
        total_cells=summary["total_cells"],
        occupied_cells=summary["occupied_cells"],
        free_cells=summary["free_cells"],
        reserved_cells=summary["reserved_cells"],
        anomaly_cells=summary["anomaly_cells"],
        avg_occupancy_rate_pct=summary["avg_occupancy_rate_pct"],
        avg_idle_booking_ratio_pct=summary["avg_idle_booking_ratio_pct"],
        avg_space_utilization_pct=summary["avg_space_utilization_pct"],
        total_turnover_count=summary["total_turnover_count"],
        open_discrepancies_total=summary["open_discrepancies_total"],
        discrepancies_by_rule=summary["discrepancies_by_rule"],
        discrepancies_by_severity=summary["discrepancies_by_severity"],
        sensor_health=health_items,
    )
