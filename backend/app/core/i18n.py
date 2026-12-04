from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.core.constants import (
    DEFAULT_LOCALE,
    DEFAULT_TIMEZONE,
    DEFAULT_UNIT_SYSTEM,
    MM_PER_INCH,
    SUPPORTED_LOCALES,
    SUPPORTED_UNIT_SYSTEMS,
    TEXT_DIRECTION_LTR,
)

_UKRAINIAN_ALPHABET: str = "абвгґдеєжзиіїйклмнопрстуфхцчшщьюя"
_UKRAINIAN_ORDER: dict[str, int] = {ch: idx for idx, ch in enumerate(_UKRAINIAN_ALPHABET)}

MESSAGES: dict[str, dict[str, str]] = {
    "uk": {
        "entity_not_found": "Запитувану сутність не знайдено.",
        "duplicate_entity": "Сутність із такими унікальними параметрами вже існує.",
        "validation_error": "Помилка перевірки вхідних даних.",
        "booking_conflict": "Комірка вже заброньована на вказаний часовий інтервал.",
        "dimension_incompatible": "Висота предмета перевищує корисну висоту комірки.",
        "invalid_credentials": "Невірна електронна пошта або пароль.",
        "invalid_token": "Недійсний або прострочений токен доступу.",
        "invalid_device_token": "Недійсний токен апаратного пристрою (X-Device-Token).",
        "permission_denied": "Недостатньо прав доступу для виконання цієї операції.",
        "database_error": "Внутрішня помилка взаємодії з базою даних.",
        "account_anonymized": "Обліковий запис знеособлено відповідно до вимог GDPR.",
        "booking_cancelled": "Бронювання успішно скасовано.",
        "calibration_saved": "Параметри калібрування датчика збережено.",
        "discrepancy_resolved": "Розбіжність успішно розв'язано.",
        "discrepancy_ignored": "Розбіжність переведено у статус проігнорованої.",
        "discrepancy_already_closed": "Розбіжність уже закрито раніше.",
        "cannot_deactivate_self": "Адміністратор не може заблокувати власний обліковий запис.",
        "cannot_modify_last_admin": "У системі має залишатися щонайменше один активний адміністратор.",
        "user_password_reset": "Пароль користувача успішно скинуто адміністратором.",
        "user_status_updated": "Статус облікового запису користувача оновлено.",
        "backup_created": "Резервну копію системи успішно створено.",
        "backup_not_found": "Запитувану резервну копію не знайдено.",
        "invalid_checksum": "Контрольна сума SHA-256 пакета даних не збігається.",
        "import_completed": "Імпорт налаштувань та даних успішно виконано.",
        "retention_purged": "Політику утримання даних успішно застосовано.",
        "certificate_revoked": "Сертифікат успішно відкликано.",
        "certificate_already_revoked": "Сертифікат уже було відкликано раніше.",
    },
    "en": {
        "entity_not_found": "The requested resource was not found.",
        "duplicate_entity": "A resource with these unique attributes already exists.",
        "validation_error": "Input data validation failed.",
        "booking_conflict": "The cell is already reserved for the specified time window.",
        "dimension_incompatible": "Item height exceeds the usable vertical clearance of the cell.",
        "invalid_credentials": "Invalid email address or password.",
        "invalid_token": "Invalid or expired access token.",
        "invalid_device_token": "Invalid IoT device token (X-Device-Token).",
        "permission_denied": "Insufficient permissions to perform this operation.",
        "database_error": "Internal database operation error.",
        "account_anonymized": "User account has been anonymized in accordance with GDPR.",
        "booking_cancelled": "Booking has been cancelled successfully.",
        "calibration_saved": "Sensor calibration parameters have been saved.",
        "discrepancy_resolved": "Discrepancy has been resolved successfully.",
        "discrepancy_ignored": "Discrepancy has been marked as ignored.",
        "discrepancy_already_closed": "Discrepancy is already closed.",
        "cannot_deactivate_self": "An administrator cannot deactivate their own account.",
        "cannot_modify_last_admin": "At least one active administrator account must remain.",
        "user_password_reset": "User password has been reset by administrator.",
        "user_status_updated": "User account status has been updated.",
        "backup_created": "System backup has been created successfully.",
        "backup_not_found": "Requested backup snapshot was not found.",
        "invalid_checksum": "Package SHA-256 integrity checksum mismatch.",
        "import_completed": "Configuration and catalog import completed successfully.",
        "retention_purged": "Data retention policy executed successfully.",
        "certificate_revoked": "Certificate has been revoked successfully.",
        "certificate_already_revoked": "Certificate has already been revoked.",
    },
}

class LocalizationService:

    @staticmethod
    def normalize_locale(raw_locale: str | None) -> str:
        if not raw_locale:
            return DEFAULT_LOCALE
        primary = raw_locale.split(",")[0].strip().lower()
        short_code = primary.split("-")[0].split("_")[0]
        return short_code if short_code in SUPPORTED_LOCALES else DEFAULT_LOCALE

    @staticmethod
    def normalize_unit_system(raw_unit: str | None) -> str:
        if not raw_unit:
            return DEFAULT_UNIT_SYSTEM
        normalized = raw_unit.strip().lower()
        return normalized if normalized in SUPPORTED_UNIT_SYSTEMS else DEFAULT_UNIT_SYSTEM

    @staticmethod
    def normalize_timezone(raw_tz: str | None) -> str:
        if not raw_tz:
            return DEFAULT_TIMEZONE
        candidate = raw_tz.strip()
        try:
            ZoneInfo(candidate)
            return candidate
        except ZoneInfoNotFoundError:
            return DEFAULT_TIMEZONE

    @staticmethod
    def translate(key: str, locale: str = DEFAULT_LOCALE, detail: str | None = None) -> str:
        lang = LocalizationService.normalize_locale(locale)
        base_text = MESSAGES.get(lang, MESSAGES[DEFAULT_LOCALE]).get(key, key)
        return f"{base_text} ({detail})" if detail else base_text

    @staticmethod
    def format_length(value_mm: int | None, unit_system: str, locale: str) -> dict | None:
        if value_mm is None:
            return None
        unit = LocalizationService.normalize_unit_system(unit_system)
        lang = LocalizationService.normalize_locale(locale)
        if unit == "imperial":
            return {
                "mm": value_mm,
                "display_value": round(value_mm / MM_PER_INCH, 2),
                "display_unit": "in",
            }
        return {
            "mm": value_mm,
            "display_value": float(value_mm),
            "display_unit": "мм" if lang == "uk" else "mm",
        }

    @staticmethod
    def format_timestamp(dt: datetime | None, locale: str, tz_name: str) -> dict | None:
        if dt is None:
            return None
        utc_dt = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
        valid_tz = LocalizationService.normalize_timezone(tz_name)
        local_dt = utc_dt.astimezone(ZoneInfo(valid_tz))
        lang = LocalizationService.normalize_locale(locale)
        formatted_local = (
            local_dt.strftime("%d.%m.%Y %H:%M:%S")
            if lang == "uk"
            else local_dt.strftime("%m/%d/%Y %I:%M:%S %p")
        )
        return {
            "utc": utc_dt.isoformat().replace("+00:00", "Z"),
            "local": formatted_local,
            "timezone": valid_tz,
            "text_direction": TEXT_DIRECTION_LTR,
        }

    @staticmethod
    def locale_sort_key(text: str, locale: str) -> tuple:
        normalized = text.strip().lower()
        lang = LocalizationService.normalize_locale(locale)
        if lang != "uk":
            return tuple((0, ord(ch)) for ch in normalized)
        return tuple(
            (0, _UKRAINIAN_ORDER[ch]) if ch in _UKRAINIAN_ORDER else (1, ord(ch))
            for ch in normalized
        )
