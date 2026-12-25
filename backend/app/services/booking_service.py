from uuid import UUID

from sqlalchemy.orm import Session

from app.core.constants import SENSOR_DEADZONE_MM
from app.core.exceptions import (
    BookingConflictError,
    DimensionIncompatibleError,
    EntityNotFoundError,
    PermissionDeniedError,
    ValidationRuleError,
)
from app.models.booking import Booking, PlacementEvent
from app.models.enums import (
    BookingStatus,
    CellLogicalStatus,
    CellPhysicalState,
    PlacementEventType,
    UserRole,
)
from app.models.user import User
from app.repositories.booking_repository import BookingRepository
from app.repositories.rack_repository import CellRepository, ItemRepository
from app.schemas.booking import BookingCreateRequest, PlacementConfirmRequest

class BookingService:

    def __init__(self, session: Session) -> None:
        self._bookings = BookingRepository(session)
        self._cells = CellRepository(session)
        self._items = ItemRepository(session)

    def list_bookings(
        self,
        cell_id: UUID | None = None,
        status: str | None = None,
        user_id: UUID | None = None,
    ) -> list[Booking]:
        return self._bookings.list_filtered(cell_id=cell_id, status=status, user_id=user_id)

    def get_booking(self, booking_id: UUID) -> Booking:
        booking = self._bookings.get_detailed(booking_id)
        if booking is None:
            raise EntityNotFoundError(detail=str(booking_id))
        return booking

    def create_booking(self, payload: BookingCreateRequest, current_user: User) -> Booking:
        if payload.end_time <= payload.start_time:
            raise ValidationRuleError(detail="end_time must be after start_time")

        cell = self._cells.get_by_id(payload.cell_id)
        if cell is None:
            raise EntityNotFoundError(detail=str(payload.cell_id))

        item = self._items.get_by_id(payload.item_id)
        if item is None or not item.is_active:
            raise EntityNotFoundError(detail=str(payload.item_id))

        usable_clearance_mm = cell.baseline_mm - SENSOR_DEADZONE_MM
        if item.expected_height_mm > usable_clearance_mm:
            raise DimensionIncompatibleError(
                detail=f"{item.expected_height_mm}mm > {usable_clearance_mm}mm"
            )

        overlaps = self._bookings.find_overlapping_bookings(
            cell_id=cell.id,
            start_time=payload.start_time,
            end_time=payload.end_time,
        )
        if overlaps:
            raise BookingConflictError(detail=cell.cell_code)

        booking = Booking(
            cell_id=cell.id,
            item_id=item.id,
            user_id=current_user.id,
            booked_by_label=current_user.public_label,
            start_time=payload.start_time,
            end_time=payload.end_time,
            status=BookingStatus.ACTIVE.value,
        )
        if cell.logical_status == CellLogicalStatus.FREE.value:
            cell.logical_status = CellLogicalStatus.RESERVED_AWAITING.value

        created = self._bookings.add_and_commit(booking)
        return self.get_booking(created.id)

    def cancel_booking(self, booking_id: UUID, current_user: User) -> Booking:
        booking = self.get_booking(booking_id)
        is_privileged = current_user.role in (UserRole.ADMIN.value, UserRole.LAB_MANAGER.value)
        if booking.user_id != current_user.id and not is_privileged:
            raise PermissionDeniedError()

        if booking.status in (BookingStatus.CANCELLED.value, BookingStatus.COMPLETED.value):
            raise ValidationRuleError(detail=f"Cannot cancel booking in status {booking.status}")

        booking.status = BookingStatus.CANCELLED.value
        if booking.cell.logical_status in (
            CellLogicalStatus.RESERVED_AWAITING.value,
            CellLogicalStatus.CONFIRMED_OCCUPIED.value,
            CellLogicalStatus.RESERVED_EXPIRED.value,
        ):
            booking.cell.logical_status = CellLogicalStatus.FREE.value

        self._bookings.commit_changes(booking)
        return booking

    def confirm_placement(
        self,
        payload: PlacementConfirmRequest,
        current_user: User,
    ) -> tuple[PlacementEvent, Booking]:
        booking = self.get_booking(payload.booking_id)
        cell = booking.cell

        if payload.event_type == PlacementEventType.PLACEMENT_CONFIRMED.value:
            sensor_verified = cell.physical_state == CellPhysicalState.OCCUPIED.value
            booking.status = BookingStatus.CONFIRMED.value
            cell.logical_status = CellLogicalStatus.CONFIRMED_OCCUPIED.value
        elif payload.event_type == PlacementEventType.REMOVAL_CONFIRMED.value:
            sensor_verified = cell.physical_state == CellPhysicalState.EMPTY.value
            booking.status = BookingStatus.COMPLETED.value
            cell.logical_status = CellLogicalStatus.FREE.value
        else:
            sensor_verified = False

        event = PlacementEvent(
            booking_id=booking.id,
            cell_id=cell.id,
            actor_user_id=current_user.id,
            event_type=payload.event_type,
            source_channel=payload.source_channel,
            measured_distance_mm=cell.last_distance_mm,
            sensor_verified=sensor_verified,
        )
        self._bookings.add_placement_event(event)
        self._bookings.commit_changes(booking)
        return event, booking
