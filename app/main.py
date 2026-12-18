"""FastAPI application entry point for Step 1: Lead Intake & Normalization."""

from __future__ import annotations

import os

from dotenv import load_dotenv
from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

load_dotenv()

from app.api.v1.actions import router as actions_router
from app.api.v1.dashboard import router as dashboard_router
from app.api.v1.leads import router as leads_router
from app.repositories.exceptions import RepositoryConfigurationError, RepositoryError


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    app = FastAPI(
        title="Agentic Lead Automation System - Lead Intake API",
        description=(
            "Step 1: Lead Intake & Normalization backend. Accepts simulated Instagram "
            "and website lead payloads, normalizes them into a canonical schema, and "
            "performs exact duplicate and possible-match detection."
        ),
        version="0.1.0",
        docs_url="/docs",
        redoc_url="/redoc",
    )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        _request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content={
                "error": "validation_error",
                "message": "Invalid lead payload.",
                "details": jsonable_encoder(exc.errors()),
            },
        )

    @app.exception_handler(RepositoryConfigurationError)
    async def repository_config_exception_handler(
        _request: Request,
        exc: RepositoryConfigurationError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "error": "database_not_configured",
                "message": str(exc),
            },
        )

    @app.exception_handler(RepositoryError)
    async def repository_exception_handler(
        _request: Request,
        exc: RepositoryError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "error": "database_unavailable",
                "message": str(exc),
            },
        )

    @app.get("/health", tags=["Health"], summary="Health check")
    def health_check() -> dict[str, str]:
        return {"status": "ok"}

    cors_raw = os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    )
    cors_origins = [o.strip() for o in cors_raw.split(",") if o.strip()]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(leads_router)
    app.include_router(actions_router)
    app.include_router(dashboard_router)
    return app


app = create_app()
