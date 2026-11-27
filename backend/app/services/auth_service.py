from datetime import datetime, timezone
import logging
import secrets
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.constants import PUBLIC_LABEL_PREFIX
from app.core.exceptions import AuthenticationError, DuplicateEntityError, EntityNotFoundError
from app.core.security import JwtTokenManager, PasswordHasher
from app.models.enums import AuditActionType, UserRole
from app.models.user import User
from app.repositories.booking_repository import BookingRepository
from app.repositories.journal_repository import SettingsRepository
from app.repositories.user_repository import UserRepository
from app.schemas.user import UserRegisterRequest, UserUpdateRequest

logger = logging.getLogger("smartrack.auth_service")

class AuthService:

    def __init__(self, session: Session) -> None:
        self._users = UserRepository(session)
        self._bookings = BookingRepository(session)
        self._settings = SettingsRepository(session)

    def get_user_by_id(self, user_id: UUID) -> User:
        user = self._users.get_by_id(user_id)
        if user is None:
            raise EntityNotFoundError(detail=str(user_id))
        return user

    def list_users(self, offset: int = 0, limit: int = 100) -> list[User]:
        return self._users.list_paginated(offset=offset, limit=limit)

    def authenticate_user(self, email: str, password: str) -> tuple[User, str]:
        user = self._users.get_by_email(email)
        if user is None or not user.is_active or user.is_anonymized:
            raise AuthenticationError("invalid_credentials")
        if not PasswordHasher.verify_password(password, user.password_hash):
            raise AuthenticationError("invalid_credentials")
        token = JwtTokenManager.create_access_token(subject=str(user.id), role=user.role)
        return user, token

    def export_personal_data(self, user_id: UUID) -> tuple[User, list[dict]]:
        user = self.get_user_by_id(user_id)
        user_bookings = self._bookings.list_filtered(user_id=user.id, limit=500)
        serialized_bookings = [
            {
                "booking_id": str(b.id),
                "cell_id": str(b.cell_id),
                "item_id": str(b.item_id),
                "booked_by_label": b.booked_by_label,
                "start_time_utc": b.start_time.isoformat(),
                "end_time_utc": b.end_time.isoformat(),
                "status": b.status,
            }
            for b in user_bookings
        ]
        return user, serialized_bookings

    def register_user(self, payload: UserRegisterRequest) -> User:
        normalized_email = payload.email.strip().lower()
        if self._users.get_by_email(normalized_email) is not None:
            raise DuplicateEntityError(detail="email")

        public_label = f"{PUBLIC_LABEL_PREFIX}{secrets.token_hex(3).upper()}"
        user = User(
            email=normalized_email,
            full_name=payload.full_name.strip(),
            public_label=public_label,
            password_hash=PasswordHasher.hash_password(payload.password),
            role=UserRole.MEMBER.value,
            preferred_locale=payload.preferred_locale,
            unit_system=payload.unit_system,
            timezone=payload.timezone,
            gdpr_consent_at=datetime.now(timezone.utc) if payload.gdpr_consent else None,
        )
        created = self._users.add_and_commit(user)
        self._settings.record_audit_event(
            action_type=AuditActionType.USER_REGISTERED.value,
            target_entity=f"user:{created.id}",
            actor_user_id=created.id,
            details_json={"public_label": created.public_label},
        )
        self._users.commit_changes(created)
        return created

    def update_user(self, user_id: UUID, payload: UserUpdateRequest) -> User:
        user = self.get_user_by_id(user_id)
        if payload.full_name is not None:
            user.full_name = payload.full_name.strip()
        if payload.role is not None:
            user.role = payload.role
        if payload.preferred_locale is not None:
            user.preferred_locale = payload.preferred_locale
        if payload.unit_system is not None:
            user.unit_system = payload.unit_system
        if payload.timezone is not None:
            user.timezone = payload.timezone
        if payload.is_active is not None:
            user.is_active = payload.is_active
        self._users.commit_changes(user)
        return user

    def anonymize_user_account(self, user_id: UUID) -> User:
        user = self.get_user_by_id(user_id)
        anon_suffix = secrets.token_hex(6)
        user.email = f"deleted-{anon_suffix}@anonymized.local"
        user.full_name = "Anonymized User"
        user.password_hash = PasswordHasher.hash_password(secrets.token_urlsafe(24))
        user.is_active = False
        user.is_anonymized = True

        self._settings.record_audit_event(
            action_type=AuditActionType.USER_ANONYMIZED.value,
            target_entity=f"user:{user.id}",
            actor_user_id=user.id,
            details_json={"retained_public_label": user.public_label},
        )
        self._users.commit_changes(user)
        logger.info("Користувача %s знеособлено згідно з GDPR.", user.id)
        return user
