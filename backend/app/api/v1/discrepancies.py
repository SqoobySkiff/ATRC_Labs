from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_request_context, require_roles
from app.api.v1.mappers import to_discrepancy_out
from app.core.i18n import LocalizationService
from app.db.session import get_db_session
from app.models.enums import DiscrepancyStatus, UserRole
from app.models.user import User
from app.schemas.business import (
    DiscrepancyDiagnoseResponse,
    DiscrepancyEvaluateRequest,
    DiscrepancyEvaluateResponse,
    DiscrepancyResolveRequest,
    DiscrepancyResolveResponse,
)
from app.schemas.common import RequestContext
from app.schemas.telemetry import DiscrepancyOut
from app.services.discrepancy_service import DiscrepancyService

discrepancies_router = APIRouter(
    prefix="/discrepancies",
    tags=["Розбіжності та AI-діагностика (Discrepancies)"],
)

@discrepancies_router.get(
    "",
    response_model=list[DiscrepancyOut],
    summary="Перелік виявлених розбіжностей із фільтрацією",
)
def list_discrepancies(
    cell_id: UUID | None = Query(default=None),
    rack_id: UUID | None = Query(default=None),
    disc_status: str | None = Query(default=None, alias="status"),
    severity: str | None = Query(default=None),
    rule_code: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    _user: User = Depends(get_current_user),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> list[DiscrepancyOut]:
    rows = DiscrepancyService(session).list_discrepancies(
        cell_id=cell_id,
        rack_id=rack_id,
        status=disc_status,
        severity=severity,
        rule_code=rule_code,
        limit=limit,
    )
    return [to_discrepancy_out(row, ctx) for row in rows]

@discrepancies_router.post(
    "/evaluate",
    response_model=DiscrepancyEvaluateResponse,
    summary="Запуск рушія правил DISC_01..DISC_07 для оцінки стану стелажів",
)
async def evaluate_discrepancies(
    payload: DiscrepancyEvaluateRequest,
    _mgr: User = Depends(require_roles(UserRole.ADMIN.value, UserRole.LAB_MANAGER.value)),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> DiscrepancyEvaluateResponse:
    created, updated, evaluated_cells = await DiscrepancyService(session).evaluate_all(
        rack_id=payload.rack_id,
        reference_time=payload.reference_time,
    )
    return DiscrepancyEvaluateResponse(
        evaluated_cells=evaluated_cells,
        created_count=len(created),
        updated_count=len(updated),
        created=[to_discrepancy_out(d, ctx) for d in created],
        updated=[to_discrepancy_out(d, ctx) for d in updated],
    )

@discrepancies_router.get(
    "/{discrepancy_id}",
    response_model=DiscrepancyOut,
    summary="Детальна картка розбіжності",
)
def get_discrepancy(
    discrepancy_id: UUID,
    _user: User = Depends(get_current_user),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> DiscrepancyOut:
    disc = DiscrepancyService(session).get_discrepancy(discrepancy_id)
    return to_discrepancy_out(disc, ctx)

@discrepancies_router.post(
    "/{discrepancy_id}/diagnose",
    response_model=DiscrepancyDiagnoseResponse,
    summary="Повторний запуск AI-діагностики (Gemini / детермінований fallback)",
)
def rediagnose_discrepancy(
    discrepancy_id: UUID,
    _mgr: User = Depends(require_roles(UserRole.ADMIN.value, UserRole.LAB_MANAGER.value)),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> DiscrepancyDiagnoseResponse:
    disc, provider = DiscrepancyService(session).rediagnose_discrepancy(discrepancy_id)
    return DiscrepancyDiagnoseResponse(
        discrepancy=to_discrepancy_out(disc, ctx),
        provider=provider,
    )

@discrepancies_router.post(
    "/{discrepancy_id}/resolve",
    response_model=DiscrepancyResolveResponse,
    summary="Вирішення або ігнорування розбіжності з опційним виконанням рекомендованої дії",
)
def resolve_discrepancy(
    discrepancy_id: UUID,
    payload: DiscrepancyResolveRequest,
    actor_user: User = Depends(require_roles(UserRole.ADMIN.value, UserRole.LAB_MANAGER.value)),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> DiscrepancyResolveResponse:
    disc, applied_action = DiscrepancyService(session).resolve_discrepancy(
        discrepancy_id=discrepancy_id,
        actor_user=actor_user,
        target_status=payload.status,
        apply_suggested_fix=payload.apply_suggested_fix,
        resolution_note=payload.resolution_note,
    )
    msg_key = (
        "discrepancy_resolved"
        if payload.status == DiscrepancyStatus.RESOLVED.value
        else "discrepancy_ignored"
    )
    return DiscrepancyResolveResponse(
        discrepancy=to_discrepancy_out(disc, ctx),
        applied_action=applied_action,
        message=LocalizationService.translate(msg_key, ctx.locale),
    )
