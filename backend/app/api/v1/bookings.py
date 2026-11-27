from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_request_context
from app.api.v1.mappers import to_booking_out, to_placement_event_out
from app.db.session import get_db_session
from app.models.user import User
from app.schemas.booking import (
    BookingCreateRequest,
    BookingOut,
    PlacementConfirmRequest,
    PlacementEventOut,
)
from app.schemas.common import RequestContext
from app.services.booking_service import BookingService

bookings_router = APIRouter(prefix="/bookings", tags=["Бронювання комірок (Bookings)"])
placements_router = APIRouter(prefix="/placements", tags=["Підтвердження розміщення (Placements)"])

@bookings_router.get("", response_model=list[BookingOut], summary="Перелік бронювань")
def list_bookings(
    cell_id: UUID | None = Query(default=None),
    booking_status: str | None = Query(default=None, alias="status"),
    _user: User = Depends(get_current_user),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> list[BookingOut]:
    bookings = BookingService(session).list_bookings(cell_id=cell_id, status=booking_status)
    return [to_booking_out(b, ctx) for b in bookings]

@bookings_router.post(
    "",
    response_model=BookingOut,
    status_code=status.HTTP_201_CREATED,
    summary="Створення нового бронювання комірки",
)
def create_booking(
    payload: BookingCreateRequest,
    current_user: User = Depends(get_current_user),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> BookingOut:
    booking = BookingService(session).create_booking(payload, current_user)
    return to_booking_out(booking, ctx)

@bookings_router.get("/{booking_id}", response_model=BookingOut, summary="Деталі бронювання")
def get_booking(
    booking_id: UUID,
    _user: User = Depends(get_current_user),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> BookingOut:
    return to_booking_out(BookingService(session).get_booking(booking_id), ctx)

@bookings_router.patch(
    "/{booking_id}/cancel",
    response_model=BookingOut,
    summary="Скасування активного бронювання",
)
def cancel_booking(
    booking_id: UUID,
    current_user: User = Depends(get_current_user),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> BookingOut:
    booking = BookingService(session).cancel_booking(booking_id, current_user)
    return to_booking_out(booking, ctx)

@placements_router.post(
    "/confirm",
    response_model=PlacementEventOut,
    status_code=status.HTTP_201_CREATED,
    summary="Підтвердження розміщення або вилучення предмета",
)
def confirm_placement(
    payload: PlacementConfirmRequest,
    current_user: User = Depends(get_current_user),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> PlacementEventOut:
    event, booking = BookingService(session).confirm_placement(payload, current_user)
    return to_placement_event_out(event, booking, ctx)
