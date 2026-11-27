import logging
from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app.core.i18n import LocalizationService

logger = logging.getLogger("smartrack.exceptions")

class AppError(Exception):

    status_code: int = status.HTTP_400_BAD_REQUEST
    error_code: str = "validation_error"

    def __init__(self, message_key: str | None = None, detail: str | None = None) -> None:
        self.message_key = message_key or self.error_code
        self.detail = detail
        super().__init__(detail or self.message_key)

class EntityNotFoundError(AppError):

    status_code = status.HTTP_404_NOT_FOUND
    error_code = "entity_not_found"

class DuplicateEntityError(AppError):

    status_code = status.HTTP_409_CONFLICT
    error_code = "duplicate_entity"

class ValidationRuleError(AppError):

    status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    error_code = "validation_error"

class BookingConflictError(AppError):

    status_code = status.HTTP_409_CONFLICT
    error_code = "booking_conflict"

class DimensionIncompatibleError(AppError):

    status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    error_code = "dimension_incompatible"

class AuthenticationError(AppError):

    status_code = status.HTTP_401_UNAUTHORIZED
    error_code = "invalid_token"

class PermissionDeniedError(AppError):

    status_code = status.HTTP_403_FORBIDDEN
    error_code = "permission_denied"

class DatabaseOperationError(AppError):

    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    error_code = "database_error"

def register_exception_handlers(app: FastAPI) -> None:

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        locale = LocalizationService.normalize_locale(request.headers.get("Accept-Language"))
        localized_message = LocalizationService.translate(exc.message_key, locale, exc.detail)
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error_code": exc.error_code,
                "message": localized_message,
                "locale": locale,
            },
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Непередбачена помилка під час обробки запиту %s: %s", request.url.path, exc)
        locale = LocalizationService.normalize_locale(request.headers.get("Accept-Language"))
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "error_code": "internal_server_error",
                "message": LocalizationService.translate("database_error", locale),
                "locale": locale,
            },
        )
