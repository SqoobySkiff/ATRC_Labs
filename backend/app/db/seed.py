from datetime import date, datetime, timedelta, timezone
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.constants import (
    DEFAULT_BASELINE_MM,
    DEFAULT_DEBOUNCE_MS,
    DEFAULT_HYSTERESIS_MM,
    DEFAULT_THRESHOLD_DELTA_MM,
    GENERIC_HEIGHT_TOLERANCE_MM,
    PROFILED_HEIGHT_TOLERANCE_MM,
)
from app.core.security import DeviceTokenManager, PasswordHasher
from app.db.session import session_manager
from app.models import (
    Booking,
    CalibrationLog,
    Cell,
    Discrepancy,
    Item,
    PlacementEvent,
    Rack,
    StateTransition,
    SystemSetting,
    TelemetryReading,
    UsageAggregate,
    User,
)
from app.models.enums import (
    BookingStatus,
    CalibrationSource,
    CellLogicalStatus,
    CellPhysicalState,
    DiscrepancyRuleCode,
    DiscrepancySeverity,
    DiscrepancyStatus,
    IngestionMode,
    PlacementEventType,
    SourceChannel,
    UserRole,
)

DEMO_RACK_DEVICE_TOKEN: str = "srk_dev_nure_lab01_demo_token"
logger = logging.getLogger("smartrack.seed")

def seed_database(session: Session) -> None:
    now_utc = datetime.now(timezone.utc)

    seed_users = [
        ("admin@nure.ua", "Адміністратор Системи", "USR-0001", UserRole.ADMIN.value, "AdminPass123!"),
        ("manager@nure.ua", "Керівник Лабораторії", "USR-0002", UserRole.LAB_MANAGER.value, "ManagerPass123!"),
        ("tech@nure.ua", "Інженер Стенду", "USR-0003", UserRole.TECHNICIAN.value, "TechPass123!"),
        ("vadym.karban@nure.ua", "Вадим Карбань", "USR-2402", UserRole.MEMBER.value, "StudentPass123!"),
    ]
    users_by_email: dict[str, User] = {}
    for email, full_name, public_label, role, raw_pwd in seed_users:
        existing = session.scalar(select(User).where(User.email == email))
        if existing is None:
            existing = User(
                email=email,
                full_name=full_name,
                public_label=public_label,
                password_hash=PasswordHasher.hash_password(raw_pwd),
                role=role,
                preferred_locale="uk",
                unit_system="metric",
                timezone="Europe/Kyiv",
                gdpr_consent_at=now_utc,
            )
            session.add(existing)
            session.flush()
        users_by_email[email] = existing

    rack = session.scalar(select(Rack).where(Rack.code == "rack-lab-01"))
    if rack is None:
        rack = Rack(
            code="rack-lab-01",
            name="Стелаж лабораторії мікропроцесорних систем ХНУРЕ",
            location="Аудиторія 314, корпус І",
            rows_count=2,
            cols_count=3,
            ble_mac_address="AA:BB:CC:11:22:33",
            device_token_hash=DeviceTokenManager.hash_token(DEMO_RACK_DEVICE_TOKEN),
            firmware_version="1.2.0",
            status="ONLINE",
            last_seen_at=now_utc,
        )
        session.add(rack)
        session.flush()

    cells_by_code: dict[str, Cell] = {}
    for row_idx in range(1, rack.rows_count + 1):
        row_letter = chr(ord("A") + row_idx - 1)
        for col_idx in range(1, rack.cols_count + 1):
            code = f"{row_letter}{col_idx}"
            cell = session.scalar(select(Cell).where(Cell.rack_id == rack.id, Cell.cell_code == code))
            if cell is None:
                cell = Cell(
                    rack_id=rack.id,
                    cell_code=code,
                    row_index=row_idx,
                    col_index=col_idx,
                    qr_token=f"qr-rack-lab-01-{code.lower()}",
                    max_height_mm=DEFAULT_BASELINE_MM,
                    baseline_mm=DEFAULT_BASELINE_MM,
                    threshold_delta_mm=DEFAULT_THRESHOLD_DELTA_MM,
                    hysteresis_mm=DEFAULT_HYSTERESIS_MM,
                    debounce_ms=DEFAULT_DEBOUNCE_MS,
                    last_distance_mm=DEFAULT_BASELINE_MM - 2,
                    physical_state=CellPhysicalState.EMPTY.value,
                    logical_status=CellLogicalStatus.FREE.value,
                )
                session.add(cell)
                session.flush()
            cells_by_code[code] = cell

    seed_items = [
        ("OSC-FNIRSI-01", "Осцилограф цифровий FNIRSI", "Digital Oscilloscope FNIRSI", "Вимірювальні прилади", 155, PROFILED_HEIGHT_TOLERANCE_MM),
        ("MM-UNIT-02", "Мультиметр лабораторний UNI-T", "Laboratory Multimeter UNI-T", "Вимірювальні прилади", 65, PROFILED_HEIGHT_TOLERANCE_MM),
        ("SOLD-LUKEY-03", "Паяльна станція Lukey 852D+", "Soldering Station Lukey 852D+", "Пайка", 140, PROFILED_HEIGHT_TOLERANCE_MM),
        ("KIT-ESP32-04", "Набір налагодження ESP32-WROOM", "ESP32-WROOM Dev Kit", "Мікроконтролери", 45, GENERIC_HEIGHT_TOLERANCE_MM),
        ("LA-SALEAE-05", "Логічний аналізатор Saleae", "Saleae Logic Analyzer", "Вимірювальні прилади", 38, PROFILED_HEIGHT_TOLERANCE_MM),
    ]
    items_by_sku: dict[str, Item] = {}
    for sku, name_uk, name_en, category, height_mm, tol_mm in seed_items:
        item = session.scalar(select(Item).where(Item.sku == sku))
        if item is None:
            item = Item(
                sku=sku,
                name_uk=name_uk,
                name_en=name_en,
                category=category,
                expected_height_mm=height_mm,
                height_tolerance_mm=tol_mm,
                description=f"Еталонний запис обладнання {sku}",
            )
            session.add(item)
            session.flush()
        items_by_sku[sku] = item

    cell_a1 = cells_by_code["A1"]
    cell_b2 = cells_by_code["B2"]
    student = users_by_email["vadym.karban@nure.ua"]
    technician = users_by_email["tech@nure.ua"]

    if session.scalar(select(Booking).where(Booking.cell_id == cell_a1.id)) is None:
        booking_a1 = Booking(
            cell_id=cell_a1.id,
            item_id=items_by_sku["OSC-FNIRSI-01"].id,
            user_id=student.id,
            booked_by_label=student.public_label,
            start_time=now_utc - timedelta(hours=1),
            end_time=now_utc + timedelta(hours=3),
            status=BookingStatus.CONFIRMED.value,
        )
        session.add(booking_a1)
        session.flush()

        cell_a1.last_distance_mm = 144
        cell_a1.physical_state = CellPhysicalState.OCCUPIED.value
        cell_a1.logical_status = CellLogicalStatus.CONFIRMED_OCCUPIED.value

        session.add(
            PlacementEvent(
                booking_id=booking_a1.id,
                cell_id=cell_a1.id,
                actor_user_id=student.id,
                event_type=PlacementEventType.PLACEMENT_CONFIRMED.value,
                source_channel=SourceChannel.ANDROID_QR.value,
                measured_distance_mm=144,
                sensor_verified=True,
            )
        )
        session.add(
            TelemetryReading(
                cell_id=cell_a1.id,
                ingestion_mode=IngestionMode.STREAM.value,
                distance_mm=144,
                baseline_mm=300,
                estimated_height_mm=156,
                is_present=True,
                sigma_mm=1.2,
                signal_quality=0.98,
                recorded_at=now_utc - timedelta(minutes=50),
            )
        )
        session.add(
            StateTransition(
                cell_id=cell_a1.id,
                matched_booking_id=booking_a1.id,
                from_state=CellPhysicalState.EMPTY.value,
                to_state=CellPhysicalState.OCCUPIED.value,
                prev_distance_mm=299,
                new_distance_mm=144,
                derived_height_mm=156,
                stabilization_ms=3100,
                occurred_at=now_utc - timedelta(minutes=51),
            )
        )

    if session.scalar(select(Booking).where(Booking.cell_id == cell_b2.id)) is None:
        booking_b2 = Booking(
            cell_id=cell_b2.id,
            item_id=items_by_sku["SOLD-LUKEY-03"].id,
            user_id=student.id,
            booked_by_label=student.public_label,
            start_time=now_utc - timedelta(minutes=10),
            end_time=now_utc + timedelta(hours=2),
            status=BookingStatus.ACTIVE.value,
        )
        session.add(booking_b2)
        cell_b2.logical_status = CellLogicalStatus.RESERVED_AWAITING.value

    if session.scalar(select(CalibrationLog).where(CalibrationLog.cell_id == cell_a1.id)) is None:
        session.add(
            CalibrationLog(
                cell_id=cell_a1.id,
                performed_by_id=technician.id,
                prev_baseline_mm=298,
                new_baseline_mm=300,
                threshold_delta_mm=25,
                hysteresis_mm=10,
                debounce_ms=3000,
                sample_sigma_mm=1.1,
                source=CalibrationSource.ANDROID_BLE.value,
            )
        )

    today = date.today()
    if session.scalar(select(UsageAggregate).where(UsageAggregate.cell_id == cell_a1.id)) is None:
        session.add(
            UsageAggregate(
                cell_id=cell_a1.id,
                period_date=today,
                period_hour=12,
                occupancy_rate_pct=78.5,
                idle_booking_ratio_pct=5.2,
                space_utilization_pct=55.7,
                turnover_count=3,
                avg_duration_sec=5400,
                discrepancy_count=0,
            )
        )

    cell_b3 = cells_by_code["B3"]
    if session.scalar(select(Discrepancy).where(Discrepancy.cell_id == cell_b3.id)) is None:
        session.add(
            Discrepancy(
                cell_id=cell_b3.id,
                booking_id=None,
                rule_code=DiscrepancyRuleCode.DISC_02_UNBOOKED_OCCUPANCY.value,
                severity=DiscrepancySeverity.MEDIUM.value,
                status=DiscrepancyStatus.OPEN.value,
                context_snapshot={"cell_code": "B3", "distance_mm": 162, "baseline_mm": 300},
                llm_root_cause="UNREGISTERED_ITEM",
                llm_confidence=0.91,
                llm_explanation_uk="У вільній комірці B3 виявлено незареєстрований предмет висотою ~138 мм.",
                llm_recommendation_uk="Перевірити вміст комірки B3 або створити бронювання для розміщеного приладу.",
                llm_suggested_fix={"action": "INSPECT_CELL", "cell_code": "B3"},
            )
        )

    default_settings = [
        (
            "telemetry.retention_days",
            {"days": 30},
            "retention",
            "Термін зберігання детальних вимірів датчиків (днів)",
        ),
        (
            "discrepancy.default_grace_sec",
            {"confirmed_empty_sec": 30, "unbooked_sec": 60, "neighbor_window_sec": 90},
            "rules",
            "Часові пороги реагування правил виявлення розбіжностей",
        ),
        (
            "i18n.defaults",
            {"locale": "uk", "unit_system": "metric", "timezone": "Europe/Kyiv"},
            "localization",
            "Типові налаштування мови, системи мір та часового поясу",
        ),
    ]
    for key, val, cat, desc in default_settings:
        if session.get(SystemSetting, key) is None:
            session.add(
                SystemSetting(
                    key=key,
                    value_json=val,
                    category=cat,
                    description_uk=desc,
                    updated_by_id=users_by_email["admin@nure.ua"].id,
                )
            )

    session.commit()

def main() -> None:
    session = session_manager.session_factory()
    try:
        seed_database(session)
        print("База даних SmartRack успішно наповнена початковими даними.")
    finally:
        session.close()

if __name__ == "__main__":
    main()
