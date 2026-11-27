from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets
from typing import Any

import bcrypt
import jwt

from app.core.config import settings
from app.core.constants import ACCESS_TOKEN_EXPIRE_MINUTES, DEVICE_TOKEN_BYTES, DEVICE_TOKEN_PREFIX
from app.core.exceptions import AuthenticationError

class PasswordHasher:

    @staticmethod
    def hash_password(plain_password: str) -> str:
        password_bytes = plain_password.encode("utf-8")
        salt = bcrypt.gensalt()
        return bcrypt.hashpw(password_bytes, salt).decode("utf-8")

    @staticmethod
    def verify_password(plain_password: str, password_hash: str) -> bool:
        if not password_hash:
            return False
        try:
            return bcrypt.checkpw(plain_password.encode("utf-8"), password_hash.encode("utf-8"))
        except ValueError:
            return False

class JwtTokenManager:

    @staticmethod
    def create_access_token(
        subject: str,
        role: str,
        expires_minutes: int = ACCESS_TOKEN_EXPIRE_MINUTES,
    ) -> str:
        now_utc = datetime.now(timezone.utc)
        payload: dict[str, Any] = {
            "sub": subject,
            "role": role,
            "iat": now_utc,
            "exp": now_utc + timedelta(minutes=expires_minutes),
        }
        return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)

    @staticmethod
    def decode_access_token(token: str) -> dict[str, Any]:
        try:
            payload = jwt.decode(
                token,
                settings.jwt_secret_key,
                algorithms=[settings.jwt_algorithm],
            )
            if "sub" not in payload or "role" not in payload:
                raise AuthenticationError("invalid_token")
            return payload
        except jwt.PyJWTError as exc:
            raise AuthenticationError("invalid_token") from exc

class DeviceTokenManager:

    @staticmethod
    def generate_token() -> tuple[str, str]:
        raw_token = f"{DEVICE_TOKEN_PREFIX}{secrets.token_urlsafe(DEVICE_TOKEN_BYTES)}"
        return raw_token, DeviceTokenManager.hash_token(raw_token)

    @staticmethod
    def hash_token(raw_token: str) -> str:
        return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()

    @staticmethod
    def verify_token(raw_token: str, expected_hash: str) -> bool:
        if not raw_token or not expected_hash:
            return False
        actual_hash = DeviceTokenManager.hash_token(raw_token)
        return hmac.compare_digest(actual_hash, expected_hash)
