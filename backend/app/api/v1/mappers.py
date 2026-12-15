from app.models.administration import CalibrationLog, SystemSetting
from app.models.booking import Booking, PlacementEvent
from app.models.cell import Cell
from app.models.discrepancy import Discrepancy
from app.models.item import Item
from app.models.rack import Rack
from app.models.telemetry import StateTransition
from app.models.user import User
from app.schemas.booking import BookingOut, PlacementEventOut
from app.schemas.common import RequestContext, build_length_out, build_timestamp_out
from app.schemas.rack import (
    CalibrationLogOut,
    CellOut,
    ItemOut,
    RackOut,
)
from app.schemas.telemetry import DiscrepancyOut, StateTransitionOut, SystemSettingOut
from app.schemas.user import UserOut
from app.services.rack_service import resolve_fsm_and_color

def to_user_out(user: User, ctx: RequestContext) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        public_label=user.public_label,
        role=user.role,
        preferred_locale=user.preferred_locale,
        unit_system=user.unit_system,
        timezone=user.timezone,
        is_active=user.is_active,
        is_anonymized=user.is_anonymized,
        created_at=build_timestamp_out(user.created_at, ctx),
    )

def to_rack_out(rack: Rack, ctx: RequestContext) -> RackOut:
    return RackOut(
        id=rack.id,
        code=rack.code,
        name=rack.name,
        location=rack.location,
        rows_count=rack.rows_count,
        cols_count=rack.cols_count,
        ble_mac_address=rack.ble_mac_address,
        firmware_version=rack.firmware_version,
        status=rack.status,
        last_seen_at=build_timestamp_out(rack.last_seen_at, ctx),
        created_at=build_timestamp_out(rack.created_at, ctx),
    )

def to_cell_out(cell: Cell, rack_code: str, ctx: RequestContext) -> CellOut:
    estimated_height_mm: int | None = None
    if cell.last_distance_mm is not None:
        estimated_height_mm = max(0, cell.baseline_mm - cell.last_distance_mm)
    fsm_state, ui_color = resolve_fsm_and_color(cell.physical_state, cell.logical_status)
    return CellOut(
        id=cell.id,
        rack_id=cell.rack_id,
        rack_code=rack_code,
        cell_code=cell.cell_code,
        sensor_code=cell.sensor_code,
        row_index=cell.row_index,
        col_index=cell.col_index,
        qr_token=cell.qr_token,
        qr_uri=cell.build_qr_uri(rack_code),
        max_height=build_length_out(cell.max_height_mm, ctx),
        baseline=build_length_out(cell.baseline_mm, ctx),
        threshold_delta=build_length_out(cell.threshold_delta_mm, ctx),
        hysteresis=build_length_out(cell.hysteresis_mm, ctx),
        debounce_ms=cell.debounce_ms,
        last_distance=build_length_out(cell.last_distance_mm, ctx),
        estimated_object_height=build_length_out(estimated_height_mm, ctx),
        physical_state=cell.physical_state,
        logical_status=cell.logical_status,
        fsm_state=fsm_state,
        ui_color=ui_color,
        updated_at=build_timestamp_out(cell.updated_at, ctx),
    )

def to_calibration_log_out(log: CalibrationLog, ctx: RequestContext) -> CalibrationLogOut:
    return CalibrationLogOut(
        id=log.id,
        cell_id=log.cell_id,
        prev_baseline_mm=build_length_out(log.prev_baseline_mm, ctx),
        new_baseline_mm=build_length_out(log.new_baseline_mm, ctx),
        threshold_delta_mm=build_length_out(log.threshold_delta_mm, ctx),
        hysteresis_mm=build_length_out(log.hysteresis_mm, ctx),
        debounce_ms=log.debounce_ms,
        sample_sigma_mm=log.sample_sigma_mm,
        source=log.source,
        calibrated_at=build_timestamp_out(log.calibrated_at, ctx),
    )

def to_item_out(item: Item, ctx: RequestContext) -> ItemOut:
    localized_name = item.name_uk if ctx.locale == "uk" else item.name_en
    return ItemOut(
        id=item.id,
        sku=item.sku,
        name=localized_name,
        name_uk=item.name_uk,
        name_en=item.name_en,
        category=item.category,
        expected_height=build_length_out(item.expected_height_mm, ctx),
        height_tolerance=build_length_out(item.height_tolerance_mm, ctx),
        description=item.description,
        is_active=item.is_active,
        created_at=build_timestamp_out(item.created_at, ctx),
    )

def to_booking_out(booking: Booking, ctx: RequestContext) -> BookingOut:
    item_name: str | None = None
    if booking.item is not None:
        item_name = booking.item.name_uk if ctx.locale == "uk" else booking.item.name_en
    return BookingOut(
        id=booking.id,
        cell_id=booking.cell_id,
        cell_code=booking.cell.cell_code if booking.cell is not None else None,
        item_id=booking.item_id,
        item_name=item_name,
        booked_by_label=booking.booked_by_label,
        start_time=build_timestamp_out(booking.start_time, ctx),
        end_time=build_timestamp_out(booking.end_time, ctx),
        status=booking.status,
        created_at=build_timestamp_out(booking.created_at, ctx),
    )

def to_placement_event_out(
    event: PlacementEvent,
    booking: Booking,
    ctx: RequestContext,
) -> PlacementEventOut:
    return PlacementEventOut(
        id=event.id,
        booking_id=event.booking_id,
        cell_id=event.cell_id,
        event_type=event.event_type,
        source_channel=event.source_channel,
        measured_distance=build_length_out(event.measured_distance_mm, ctx),
        sensor_verified=event.sensor_verified,
        booking_status=booking.status,
        cell_logical_status=booking.cell.logical_status,
        created_at=build_timestamp_out(event.created_at, ctx),
    )

def to_transition_out(tr: StateTransition, ctx: RequestContext) -> StateTransitionOut:
    return StateTransitionOut(
        id=tr.id,
        cell_id=tr.cell_id,
        matched_booking_id=tr.matched_booking_id,
        from_state=tr.from_state,
        to_state=tr.to_state,
        prev_distance=build_length_out(tr.prev_distance_mm, ctx),
        new_distance=build_length_out(tr.new_distance_mm, ctx),
        derived_height=build_length_out(tr.derived_height_mm, ctx),
        stabilization_ms=tr.stabilization_ms,
        occurred_at=build_timestamp_out(tr.occurred_at, ctx),
    )

def to_discrepancy_out(disc: Discrepancy, ctx: RequestContext) -> DiscrepancyOut:
    return DiscrepancyOut(
        id=disc.id,
        cell_id=disc.cell_id,
        booking_id=disc.booking_id,
        rule_code=disc.rule_code,
        severity=disc.severity,
        status=disc.status,
        context_snapshot=disc.context_snapshot,
        llm_root_cause=disc.llm_root_cause,
        llm_confidence=disc.llm_confidence,
        llm_explanation_uk=disc.llm_explanation_uk,
        llm_recommendation_uk=disc.llm_recommendation_uk,
        llm_suggested_fix=disc.llm_suggested_fix,
        detected_at=build_timestamp_out(disc.detected_at, ctx),
        resolved_at=build_timestamp_out(disc.resolved_at, ctx),
    )

def to_setting_out(setting: SystemSetting, ctx: RequestContext) -> SystemSettingOut:
    return SystemSettingOut(
        key=setting.key,
        value_json=setting.value_json,
        category=setting.category,
        description_uk=setting.description_uk,
        updated_at=build_timestamp_out(setting.updated_at, ctx),
    )
