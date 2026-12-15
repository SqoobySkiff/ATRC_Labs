import argparse
from datetime import datetime, timezone
import logging

from sqlalchemy import select, text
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
from app.db.base import Base
from app.db.session import session_manager
from app.models import (
    Cell,
    Item,
    Rack,
    SystemSetting,
    User,
)
from app.models.enums import (
    CellLogicalStatus,
    CellPhysicalState,
    UserRole,
)

DEMO_RACK_DEVICE_TOKEN: str = "srk_dev_nure_lab01_demo_token"
logger = logging.getLogger("smartrack.seed")

def reset_database(session: Session) -> None:
    table_names = ", ".join(f'"{t.name}"' for t in reversed(Base.metadata.sorted_tables))
    session.execute(text(f"TRUNCATE TABLE {table_names} RESTART IDENTITY CASCADE"))
    session.commit()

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
            rows_count=1,
            cols_count=4,
            ble_mac_address="AA:BB:CC:11:22:33",
            device_token_hash=DeviceTokenManager.hash_token(DEMO_RACK_DEVICE_TOKEN),
            firmware_version="1.3.0",
            status="ONLINE",
            last_seen_at=None,
        )
        session.add(rack)
        session.flush()

    existing_cells = session.scalars(select(Cell).where(Cell.rack_id == rack.id)).all()
    if not existing_cells:
        for row_idx in range(1, rack.rows_count + 1):
            row_letter = chr(ord("A") + row_idx - 1)
            for col_idx in range(1, rack.cols_count + 1):
                code = f"{row_letter}{col_idx}"
                cell = Cell(
                    rack_id=rack.id,
                    cell_code=code,
                    sensor_code=code,
                    row_index=row_idx,
                    col_index=col_idx,
                    qr_token=f"qr-rack-lab-01-{code.lower()}",
                    max_height_mm=DEFAULT_BASELINE_MM,
                    baseline_mm=DEFAULT_BASELINE_MM,
                    threshold_delta_mm=DEFAULT_THRESHOLD_DELTA_MM,
                    hysteresis_mm=DEFAULT_HYSTERESIS_MM,
                    debounce_ms=DEFAULT_DEBOUNCE_MS,
                    last_distance_mm=None,
                    physical_state=CellPhysicalState.EMPTY.value,
                    logical_status=CellLogicalStatus.FREE.value,
                )
                session.add(cell)
                session.flush()

    seed_items = [
        ("OSC-FNIRSI-01", "Осцилограф цифровий FNIRSI", "Digital Oscilloscope FNIRSI", "Вимірювальні прилади", 155, PROFILED_HEIGHT_TOLERANCE_MM),
        ("MM-UNIT-02", "Мультиметр лабораторний UNI-T", "Laboratory Multimeter UNI-T", "Вимірювальні прилади", 65, PROFILED_HEIGHT_TOLERANCE_MM),
        ("SOLD-LUKEY-03", "Паяльна станція Lukey 852D+", "Soldering Station Lukey 852D+", "Пайка", 140, PROFILED_HEIGHT_TOLERANCE_MM),
        ("KIT-ESP32-04", "Набір налагодження ESP32-WROOM", "ESP32-WROOM Dev Kit", "Мікроконтролери", 45, GENERIC_HEIGHT_TOLERANCE_MM),
        ("LA-SALEAE-05", "Логічний аналізатор Saleae", "Saleae Logic Analyzer", "Вимірювальні прилади", 38, PROFILED_HEIGHT_TOLERANCE_MM),
    ]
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
    parser = argparse.ArgumentParser(description="Ініціалізація БД SmartRack (1x4)")
    parser.add_argument("--reset", action="store_true", help="Повністю очистити БД перед початковим наповненням")
    args = parser.parse_args()

    session = session_manager.session_factory()
    try:
        if args.reset:
            reset_database(session)
        seed_database(session)
        print("База даних SmartRack успішно ініціалізована під реальний стелаж 1x4 (A1-A4).")
    finally:
        session.close()

if __name__ == "__main__":
    main()
