from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import secrets
from typing import Any
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.constants import (
    BACKUP_SCHEMA_VERSION,
    DEFAULT_ARCHIVE_RETENTION_DAYS,
    DEFAULT_TELEMETRY_RETENTION_DAYS,
    PUBLIC_LABEL_PREFIX,
)
from app.core.exceptions import (
    DatabaseOperationError,
    DuplicateEntityError,
    EntityNotFoundError,
    ValidationRuleError,
)
from app.core.security import PasswordHasher
from app.models.administration import AuditLog, SystemSetting
from app.models.enums import AuditActionType, DiscrepancyStatus, UserRole
from app.models.item import Item
from app.models.user import User
from app.repositories.admin_repository import AdminRepository, CertificateRepository
from app.repositories.discrepancy_repository import DiscrepancyRepository
from app.repositories.journal_repository import SettingsRepository
from app.repositories.rack_repository import ItemRepository, RackRepository
from app.repositories.user_repository import UserRepository
from app.services.certificate_service import CertificateService
from app.services.ws_manager import ws_manager

class AdminService:

    def __init__(self, session: Session) -> None:
        self._session = session
        self._admin = AdminRepository(session)
        self._users = UserRepository(session)
        self._racks = RackRepository(session)
        self._items = ItemRepository(session)
        self._settings = SettingsRepository(session)
        self._discrepancies = DiscrepancyRepository(session)
        self._certs = CertificateRepository(session)

    @staticmethod
    def compute_checksum(data: dict[str, Any]) -> str:
        canonical = json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    @staticmethod
    def _backups_path() -> Path:
        base = Path(settings.backups_dir)
        if not base.is_absolute():
            base = Path(__file__).resolve().parent.parent.parent / base
        base.mkdir(parents=True, exist_ok=True)
        return base

    def create_staff_user(
        self,
        email: str,
        full_name: str,
        password: str,
        role: str,
        preferred_locale: str,
        unit_system: str,
        tz_name: str,
        actor_user: User,
    ) -> User:
        normalized_email = email.strip().lower()
        if self._users.get_by_email(normalized_email) is not None:
            raise DuplicateEntityError(detail="email")

        public_label = f"{PUBLIC_LABEL_PREFIX}{secrets.token_hex(3).upper()}"
        user = User(
            email=normalized_email,
            full_name=full_name.strip(),
            public_label=public_label,
            password_hash=PasswordHasher.hash_password(password),
            role=role,
            preferred_locale=preferred_locale,
            unit_system=unit_system,
            timezone=tz_name,
            gdpr_consent_at=datetime.now(timezone.utc),
        )
        created = self._users.add_and_commit(user)
        self._settings.record_audit_event(
            action_type=AuditActionType.USER_CREATED_BY_ADMIN.value,
            target_entity=f"user:{created.id}",
            actor_user_id=actor_user.id,
            details_json={"role": role, "public_label": created.public_label},
        )
        self._users.commit_changes(created)
        return created

    def set_user_active_status(self, user_id: UUID, is_active: bool, actor_user: User) -> User:
        user = self._users.get_by_id(user_id)
        if user is None:
            raise EntityNotFoundError(detail=str(user_id))
        if user.id == actor_user.id and not is_active:
            raise ValidationRuleError(message_key="cannot_deactivate_self")
        if user.role == UserRole.ADMIN.value and user.is_active and not is_active:
            if self._admin.count_active_admins() <= 1:
                raise ValidationRuleError(message_key="cannot_modify_last_admin")

        user.is_active = is_active
        self._settings.record_audit_event(
            action_type=AuditActionType.USER_STATUS_CHANGED.value,
            target_entity=f"user:{user.id}",
            actor_user_id=actor_user.id,
            details_json={"is_active": is_active},
        )
        self._users.commit_changes(user)
        return user

    def reset_user_password(self, user_id: UUID, new_password: str, actor_user: User) -> User:
        user = self._users.get_by_id(user_id)
        if user is None:
            raise EntityNotFoundError(detail=str(user_id))
        user.password_hash = PasswordHasher.hash_password(new_password)
        self._settings.record_audit_event(
            action_type=AuditActionType.USER_PASSWORD_RESET.value,
            target_entity=f"user:{user.id}",
            actor_user_id=actor_user.id,
        )
        self._users.commit_changes(user)
        return user

    def list_audit_logs(
        self,
        action_type: str | None = None,
        actor_user_id: UUID | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
        limit: int = 100,
    ) -> list[AuditLog]:
        return self._admin.list_audit_logs(
            action_type=action_type,
            actor_user_id=actor_user_id,
            since=since,
            until=until,
            limit=limit,
        )

    def get_system_health(self) -> dict:
        row_counts = self._admin.get_table_row_counts()
        racks = self._racks.list_all_racks()
        open_discs = self._discrepancies.list_filtered(status=DiscrepancyStatus.OPEN.value, limit=500)
        certs = self._certs.list_all_ordered()
        now_utc = datetime.now(timezone.utc)

        active_certs = 0
        expiring_certs = 0
        for cert in certs:
            eff_status, _days = CertificateService.compute_effective_status(cert, now_utc)
            if eff_status == "ACTIVE":
                active_certs += 1
            elif eff_status == "EXPIRING_SOON":
                active_certs += 1
                expiring_certs += 1

        ws_connections = sum(len(conns) for conns in ws_manager._connections.values())
        return {
            "status": "ok",
            "checked_at_utc": now_utc,
            "table_row_counts": row_counts,
            "racks_total": len(racks),
            "racks_online": sum(1 for r in racks if r.status == "ONLINE"),
            "open_discrepancies": len(open_discs),
            "active_ws_connections": ws_connections,
            "active_certificates": active_certs,
            "expiring_soon_certificates": expiring_certs,
        }

    def purge_expired_data(
        self,
        actor_user: User,
        dry_run: bool = True,
        telemetry_retention_days: int | None = None,
        archive_retention_days: int | None = None,
        include_archives: bool = False,
    ) -> dict:
        setting = self._settings.get_by_key("telemetry.retention_days")
        configured_days = (
            int(setting.value_json.get("days", DEFAULT_TELEMETRY_RETENTION_DAYS))
            if setting and isinstance(setting.value_json, dict)
            else DEFAULT_TELEMETRY_RETENTION_DAYS
        )
        tel_days = telemetry_retention_days if telemetry_retention_days is not None else configured_days
        arch_days = archive_retention_days if archive_retention_days is not None else DEFAULT_ARCHIVE_RETENTION_DAYS

        now_utc = datetime.now(timezone.utc)
        tel_cutoff = now_utc - timedelta(days=tel_days)
        arch_cutoff = now_utc - timedelta(days=arch_days)

        tel_count = self._admin.purge_telemetry_before(tel_cutoff, dry_run=dry_run)
        tr_count = 0
        pe_count = 0
        if include_archives:
            tr_count, pe_count = self._admin.purge_archives_before(arch_cutoff, dry_run=dry_run)

        if not dry_run:
            self._settings.record_audit_event(
                action_type=AuditActionType.DATA_RETENTION_PURGED.value,
                target_entity="system:retention",
                actor_user_id=actor_user.id,
                details_json={
                    "telemetry_deleted": tel_count,
                    "transitions_deleted": tr_count,
                    "placement_events_deleted": pe_count,
                    "telemetry_retention_days": tel_days,
                },
            )
            self._settings.commit_changes()

        return {
            "dry_run": dry_run,
            "telemetry_retention_days": tel_days,
            "archive_retention_days": arch_days,
            "telemetry_readings_affected": tel_count,
            "state_transitions_affected": tr_count,
            "placement_events_affected": pe_count,
            "executed_at_utc": now_utc,
        }

    def export_bundle(
        self,
        actor_user: User,
        include_settings: bool = True,
        include_items: bool = True,
        include_racks: bool = True,
        record_audit: bool = True,
    ) -> dict[str, Any]:
        sections: dict[str, Any] = {}
        if include_settings:
            sections["system_settings"] = [
                {
                    "key": s.key,
                    "value_json": s.value_json,
                    "category": s.category,
                    "description_uk": s.description_uk,
                }
                for s in self._settings.list_all_settings()
            ]
        if include_items:
            sections["items"] = [
                {
                    "sku": i.sku,
                    "name_uk": i.name_uk,
                    "name_en": i.name_en,
                    "category": i.category,
                    "expected_height_mm": i.expected_height_mm,
                    "height_tolerance_mm": i.height_tolerance_mm,
                    "description": i.description,
                    "is_active": i.is_active,
                }
                for i in self._items.list_active(include_inactive=True)
            ]
        if include_racks:
            racks_data = []
            for r in self._racks.list_all_racks():
                full_r = self._racks.get_with_cells(r.id)
                if full_r is None:
                    continue
                racks_data.append(
                    {
                        "code": full_r.code,
                        "name": full_r.name,
                        "location": full_r.location,
                        "rows_count": full_r.rows_count,
                        "cols_count": full_r.cols_count,
                        "ble_mac_address": full_r.ble_mac_address,
                        "firmware_version": full_r.firmware_version,
                        "status": full_r.status,
                        "cells": [
                            {
                                "cell_code": c.cell_code,
                                "sensor_code": c.sensor_code,
                                "row_index": c.row_index,
                                "col_index": c.col_index,
                                "baseline_mm": c.baseline_mm,
                                "max_height_mm": c.max_height_mm,
                                "threshold_delta_mm": c.threshold_delta_mm,
                                "hysteresis_mm": c.hysteresis_mm,
                                "debounce_ms": c.debounce_ms,
                            }
                            for c in full_r.cells
                        ],
                    }
                )
            sections["racks"] = racks_data

        checksum = self.compute_checksum(sections)
        now_utc = datetime.now(timezone.utc)
        bundle = {
            "schema_version": BACKUP_SCHEMA_VERSION,
            "exported_at_utc": now_utc.isoformat().replace("+00:00", "Z"),
            "sha256_checksum": checksum,
            "data": sections,
        }
        if record_audit:
            self._settings.record_audit_event(
                action_type=AuditActionType.DATA_EXPORTED.value,
                target_entity="system:export",
                actor_user_id=actor_user.id,
                details_json={"sha256_checksum": checksum},
            )
            self._settings.commit_changes()
        return bundle

    def create_backup(self, actor_user: User) -> dict[str, Any]:
        bundle = self.export_bundle(actor_user=actor_user, record_audit=False)
        now_utc = datetime.now(timezone.utc)
        backup_id = f"bkp-{now_utc.strftime('%Y%m%dT%H%M%SZ')}-{secrets.token_hex(3)}"
        target_file = self._backups_path() / f"{backup_id}.json"
        serialized = json.dumps(bundle, ensure_ascii=False, indent=2)
        target_file.write_text(serialized, encoding="utf-8")

        self._settings.record_audit_event(
            action_type=AuditActionType.BACKUP_CREATED.value,
            target_entity=f"backup:{backup_id}",
            actor_user_id=actor_user.id,
            details_json={"sha256_checksum": bundle["sha256_checksum"], "size_bytes": target_file.stat().st_size},
        )
        self._settings.commit_changes()

        return {
            "backup_id": backup_id,
            "filename": target_file.name,
            "size_bytes": target_file.stat().st_size,
            "sha256_checksum": bundle["sha256_checksum"],
            "created_at_utc": now_utc,
            "settings_count": len(bundle["data"].get("system_settings", [])),
            "items_count": len(bundle["data"].get("items", [])),
            "racks_count": len(bundle["data"].get("racks", [])),
        }

    def list_backups(self) -> list[dict[str, Any]]:
        backups_dir = self._backups_path()
        entries: list[dict[str, Any]] = []
        for path in sorted(backups_dir.glob("bkp-*.json"), reverse=True):
            try:
                content = json.loads(path.read_text(encoding="utf-8"))
                data = content.get("data", {})
                entries.append(
                    {
                        "backup_id": path.stem,
                        "filename": path.name,
                        "size_bytes": path.stat().st_size,
                        "sha256_checksum": content.get("sha256_checksum", ""),
                        "created_at_utc": datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc),
                        "settings_count": len(data.get("system_settings", [])),
                        "items_count": len(data.get("items", [])),
                        "racks_count": len(data.get("racks", [])),
                    }
                )
            except (ValueError, OSError):
                continue
        return entries

    def load_backup_bundle(self, backup_id: str) -> dict[str, Any]:
        safe_id = Path(backup_id).name
        if safe_id != backup_id or not safe_id.startswith("bkp-"):
            raise EntityNotFoundError(message_key="backup_not_found", detail=backup_id)
        target_file = self._backups_path() / f"{safe_id}.json"
        if not target_file.is_file():
            raise EntityNotFoundError(message_key="backup_not_found", detail=backup_id)
        return json.loads(target_file.read_text(encoding="utf-8"))

    def import_bundle(
        self,
        data: dict[str, Any],
        actor_user: User,
        expected_checksum: str | None = None,
        dry_run: bool = False,
    ) -> dict[str, Any]:
        actual_checksum = self.compute_checksum(data)
        if expected_checksum is not None and actual_checksum != expected_checksum.strip().lower():
            raise ValidationRuleError(message_key="invalid_checksum")

        settings_upserted = 0
        items_created = 0
        items_updated = 0
        racks_updated = 0

        try:
            for s_row in data.get("system_settings", []):
                key = str(s_row["key"]).strip()
                existing_s = self._settings.get_by_key(key)
                if not dry_run:
                    if existing_s is not None:
                        existing_s.value_json = s_row["value_json"]
                        existing_s.category = str(s_row.get("category", existing_s.category))
                        existing_s.description_uk = str(s_row.get("description_uk", existing_s.description_uk))
                        existing_s.updated_by_id = actor_user.id
                    else:
                        self._session.add(
                            SystemSetting(
                                key=key,
                                value_json=s_row["value_json"],
                                category=str(s_row.get("category", "general")),
                                description_uk=str(s_row.get("description_uk", key)),
                                updated_by_id=actor_user.id,
                            )
                        )
                settings_upserted += 1

            for i_row in data.get("items", []):
                sku = str(i_row["sku"]).strip()
                existing_i = self._items.get_by_sku(sku)
                if existing_i is not None:
                    if not dry_run:
                        existing_i.name_uk = str(i_row["name_uk"]).strip()
                        existing_i.name_en = str(i_row["name_en"]).strip()
                        existing_i.category = str(i_row["category"]).strip()
                        existing_i.expected_height_mm = int(i_row["expected_height_mm"])
                        existing_i.height_tolerance_mm = int(i_row["height_tolerance_mm"])
                        existing_i.description = i_row.get("description")
                        existing_i.is_active = bool(i_row.get("is_active", True))
                    items_updated += 1
                else:
                    if not dry_run:
                        self._session.add(
                            Item(
                                sku=sku,
                                name_uk=str(i_row["name_uk"]).strip(),
                                name_en=str(i_row["name_en"]).strip(),
                                category=str(i_row["category"]).strip(),
                                expected_height_mm=int(i_row["expected_height_mm"]),
                                height_tolerance_mm=int(i_row["height_tolerance_mm"]),
                                description=i_row.get("description"),
                                is_active=bool(i_row.get("is_active", True)),
                            )
                        )
                    items_created += 1

            for r_row in data.get("racks", []):
                rack = self._racks.get_by_code(str(r_row["code"]).strip())
                if rack is not None:
                    if not dry_run:
                        rack.name = str(r_row.get("name", rack.name)).strip()
                        rack.location = str(r_row.get("location", rack.location)).strip()
                        rack.firmware_version = str(r_row.get("firmware_version", rack.firmware_version)).strip()
                    racks_updated += 1

            if not dry_run:
                self._settings.record_audit_event(
                    action_type=AuditActionType.DATA_IMPORTED.value,
                    target_entity="system:import",
                    actor_user_id=actor_user.id,
                    details_json={
                        "sha256_checksum": actual_checksum,
                        "settings_upserted": settings_upserted,
                        "items_created": items_created,
                        "items_updated": items_updated,
                        "racks_updated": racks_updated,
                    },
                )
                self._session.commit()
        except SQLAlchemyError as exc:
            self._session.rollback()
            raise DatabaseOperationError() from exc

        return {
            "dry_run": dry_run,
            "sha256_checksum": actual_checksum,
            "settings_upserted": settings_upserted,
            "items_created": items_created,
            "items_updated": items_updated,
            "racks_updated": racks_updated,
        }
