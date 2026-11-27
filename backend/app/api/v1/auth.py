from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_request_context, require_roles
from app.api.v1.mappers import to_user_out
from app.core.i18n import LocalizationService
from app.db.session import get_db_session
from app.models.enums import UserRole
from app.models.user import User
from app.schemas.common import LocalizedMessageOut, RequestContext, build_timestamp_out
from app.schemas.user import (
    GdprExportOut,
    TokenResponse,
    UserLoginRequest,
    UserOut,
    UserRegisterRequest,
    UserUpdateRequest,
)
from app.services.auth_service import AuthService

auth_router = APIRouter(prefix="/auth", tags=["Автентифікація (Auth)"])
users_router = APIRouter(prefix="/users", tags=["Користувачі та GDPR (Users)"])

@auth_router.post(
    "/register",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
    summary="Реєстрація нового користувача",
)
def register_user(
    payload: UserRegisterRequest,
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> UserOut:
    user = AuthService(session).register_user(payload)
    return to_user_out(user, ctx)

@auth_router.post("/login", response_model=TokenResponse, summary="Автентифікація та видача JWT")
def login_user(
    payload: UserLoginRequest,
    session: Session = Depends(get_db_session),
) -> TokenResponse:
    user, token = AuthService(session).authenticate_user(payload.email, payload.password)
    return TokenResponse(access_token=token, role=user.role, public_label=user.public_label)

@users_router.get("/me", response_model=UserOut, summary="Поточний профіль користувача")
def get_my_profile(
    current_user: User = Depends(get_current_user),
    ctx: RequestContext = Depends(get_request_context),
) -> UserOut:
    return to_user_out(current_user, ctx)

@users_router.get(
    "/me/export",
    response_model=GdprExportOut,
    summary="Експорт персональних даних (GDPR Art. 15/20)",
)
def export_my_gdpr_data(
    current_user: User = Depends(get_current_user),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> GdprExportOut:
    user, bookings = AuthService(session).export_personal_data(current_user.id)
    return GdprExportOut(
        profile=to_user_out(user, ctx),
        bookings_count=len(bookings),
        bookings=bookings,
        exported_at=build_timestamp_out(datetime.now(timezone.utc), ctx),
    )

@users_router.delete(
    "/me",
    response_model=LocalizedMessageOut,
    summary="Знеособлення облікового запису (GDPR Art. 17)",
)
def delete_my_account(
    current_user: User = Depends(get_current_user),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> LocalizedMessageOut:
    AuthService(session).anonymize_user_account(current_user.id)
    return LocalizedMessageOut(
        message=LocalizationService.translate("account_anonymized", ctx.locale),
        locale=ctx.locale,
    )

@users_router.get("", response_model=list[UserOut], summary="Список користувачів (ADMIN)")
def list_users(
    _admin: User = Depends(require_roles(UserRole.ADMIN.value, UserRole.LAB_MANAGER.value)),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> list[UserOut]:
    users = AuthService(session).list_users()
    return [to_user_out(user, ctx) for user in users]

@users_router.patch("/{user_id}", response_model=UserOut, summary="Оновлення користувача (ADMIN)")
def update_user_by_id(
    user_id: UUID,
    payload: UserUpdateRequest,
    _admin: User = Depends(require_roles(UserRole.ADMIN.value)),
    ctx: RequestContext = Depends(get_request_context),
    session: Session = Depends(get_db_session),
) -> UserOut:
    user = AuthService(session).update_user(user_id, payload)
    return to_user_out(user, ctx)
