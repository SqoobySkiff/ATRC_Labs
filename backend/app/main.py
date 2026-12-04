from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.admin import admin_router
from app.api.v1.analytics import analytics_router
from app.api.v1.auth import auth_router, users_router
from app.api.v1.bookings import bookings_router, placements_router
from app.api.v1.discrepancies import discrepancies_router
from app.api.v1.racks import cells_router, items_router, racks_router
from app.api.v1.telemetry import (
    health_router,
    journals_router,
    settings_router,
    telemetry_router,
    ws_router,
)
from app.core.config import settings
from app.core.exceptions import register_exception_handlers

API_V1_PREFIX = "/api/v1"

def create_application() -> FastAPI:
    application = FastAPI(
        title="SmartRack Server API",
        description=(
            "Програмна система для обліку зайнятості комірок за даними датчиків відстані "
            "(Серверна частина: БД, API, бізнес-логіка та адміністрування, ХНУРЕ, ПЗПІ-24-2)."
        ),
        version=settings.app_version,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(application)

    for router in (
        health_router,
        auth_router,
        users_router,
        racks_router,
        cells_router,
        items_router,
        bookings_router,
        placements_router,
        telemetry_router,
        journals_router,
        discrepancies_router,
        analytics_router,
        settings_router,
        admin_router,
    ):
        application.include_router(router, prefix=API_V1_PREFIX)

    application.include_router(ws_router)
    return application

app = create_application()
