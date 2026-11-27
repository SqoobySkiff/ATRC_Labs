from collections.abc import Callable
from uuid import UUID

from fastapi import Depends, Header, Security
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.exceptions import AuthenticationError, PermissionDeniedError
from app.core.i18n import LocalizationService
from app.core.security import DeviceTokenManager, JwtTokenManager
from app.db.session import get_db_session
from app.models.rack import Rack
from app.models.user import User
from app.repositories.rack_repository import RackRepository
from app.repositories.user_repository import UserRepository
from app.schemas.common import RequestContext

bearer_scheme = HTTPBearer(auto_error=False)
device_token_header = APIKeyHeader(name="X-Device-Token", auto_error=False)

def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Security(bearer_scheme),
    session: Session = Depends(get_db_session),
) -> User:
    if credentials is None or not credentials.credentials:
        raise AuthenticationError("invalid_token")
    payload = JwtTokenManager.decode_access_token(credentials.credentials)
    try:
        user_id = UUID(str(payload["sub"]))
    except ValueError as exc:
        raise AuthenticationError("invalid_token") from exc

    user = UserRepository(session).get_by_id(user_id)
    if user is None or not user.is_active or user.is_anonymized:
        raise AuthenticationError("invalid_token")
    return user

def get_optional_user(
    credentials: HTTPAuthorizationCredentials | None = Security(bearer_scheme),
    session: Session = Depends(get_db_session),
) -> User | None:
    if credentials is None or not credentials.credentials:
        return None
    try:
        return get_current_user(credentials=credentials, session=session)
    except AuthenticationError:
        return None

def require_roles(*allowed_roles: str) -> Callable[[User], User]:

    def _role_guard(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_roles:
            raise PermissionDeniedError()
        return current_user

    return _role_guard

def verify_device_token(
    x_device_token: str | None = Security(device_token_header),
    x_rack_code: str | None = Header(default=None, alias="X-Rack-Code"),
    session: Session = Depends(get_db_session),
) -> Rack:
    if not x_device_token:
        raise AuthenticationError("invalid_device_token")

    rack_repo = RackRepository(session)
    if x_rack_code:
        rack = rack_repo.get_by_code(x_rack_code)
        if rack and DeviceTokenManager.verify_token(x_device_token, rack.device_token_hash):
            return rack
        raise AuthenticationError("invalid_device_token")

    for rack in rack_repo.list_all_racks():
        if DeviceTokenManager.verify_token(x_device_token, rack.device_token_hash):
            return rack
    raise AuthenticationError("invalid_device_token")

def get_request_context(
    accept_language: str | None = Header(default=None, alias="Accept-Language"),
    x_unit_system: str | None = Header(default=None, alias="X-Unit-System"),
    x_timezone: str | None = Header(default=None, alias="X-Timezone"),
    current_user: User | None = Depends(get_optional_user),
) -> RequestContext:
    raw_locale = accept_language or (current_user.preferred_locale if current_user else None)
    raw_unit = x_unit_system or (current_user.unit_system if current_user else None)
    raw_tz = x_timezone or (current_user.timezone if current_user else None)
    return RequestContext(
        locale=LocalizationService.normalize_locale(raw_locale),
        unit_system=LocalizationService.normalize_unit_system(raw_unit),
        timezone=LocalizationService.normalize_timezone(raw_tz),
    )
