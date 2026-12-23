from __future__ import annotations

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from zonda import __version__
from zonda.api.routers import (
    auth,
    driver,
    fleet,
    geocoding,
    plan_jobs,
    plans,
    shipments,
    tracking,
    users,
)
from zonda.config import get_settings
from zonda.domain.ports import RoutingError


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Zonda API",
        version=__version__,
        description="Planificación y optimización de rutas de reparto de última milla.",
        # En producción no se publica la documentación interactiva de la API.
        docs_url=None if settings.environment == "production" else "/docs",
        redoc_url=None if settings.environment == "production" else "/redoc",
        openapi_url=None if settings.environment == "production" else "/openapi.json",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(ValueError)
    async def _domain_error(_: Request, exc: ValueError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, content={"detail": str(exc)}
        )

    @app.exception_handler(RoutingError)
    async def _routing_error(_: Request, exc: RoutingError) -> JSONResponse:
        return JSONResponse(status_code=status.HTTP_502_BAD_GATEWAY, content={"detail": str(exc)})

    @app.get("/health", tags=["sistema"])
    def health() -> dict[str, str]:
        return {
            "status": "ok",
            "version": __version__,
            "matrix_provider": settings.matrix_provider,
            "optimizer": settings.optimizer,
        }

    for router in (
        auth.router,
        users.router,
        driver.router,
        fleet.router,
        shipments.router,
        geocoding.router,
        plans.router,
        plan_jobs.router,
        tracking.router,
    ):
        app.include_router(router, prefix="/api")
    return app


app = create_app()
