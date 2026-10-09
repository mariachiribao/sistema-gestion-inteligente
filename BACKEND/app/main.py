"""Punto de entrada FastAPI y composición de dependencias compartidas por proceso."""

import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.gzip import GZipMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import Response

from app.api.routes import router
from app.core.config import settings
from app.core.database import async_pool, close_pool, open_pool
from app.core.logging import configure_logging
from app.integrations.ollama import OllamaClient
from app.integrations.usig import USIGClient
from app.services.geocoding import GeocodingService
from app.services.query import QueryService
from app.repositories.activity import ActivityRepository
from app.repositories.territory import TerritoryRepository
from app.repositories.urban_uses import UrbanUseRuleRepository
from app.services.territory import TerritoryService
from app.services.urban_evaluation import UrbanEvaluationService

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging(settings.log_level)

    usig: USIGClient | None = None
    ollama: OllamaClient | None = None

    try:
        # Database
        await open_pool()
        app.state.db_pool = async_pool()

        # External clients
        usig = USIGClient(
            settings.usig_rest_url,
            settings.usig_root_url,
            settings.usig_geocoder_url,
            timeout=settings.usig_timeout_seconds,
            max_retries=settings.usig_max_retries,
            max_concurrency=settings.usig_max_concurrency,
        )

        ollama = OllamaClient(
            settings.ollama_base_url,
            settings.ollama_chat_model,
            settings.ollama_embed_model,
            chat_timeout=settings.ollama_chat_timeout_seconds,
            embed_timeout=settings.ollama_embed_timeout_seconds,
            max_retries=settings.ollama_max_retries,
            chat_max_concurrency=settings.ollama_chat_max_concurrency,
            embed_max_concurrency=settings.ollama_embed_max_concurrency,
        )

        # Application services
        app.state.usig = usig
        app.state.ollama = ollama

        app.state.geocoding_service = GeocodingService(
            usig,
        )

        territory_repository = TerritoryRepository(app.state.db_pool)
        territory_service = TerritoryService(territory_repository)
        urban_use_rule_repository = UrbanUseRuleRepository(app.state.db_pool)

        activity_repository = ActivityRepository()
        urban_evaluation_service = UrbanEvaluationService(
            activity_repository,
            urban_use_rule_repository,
        )

        app.state.territory_repository = territory_repository
        app.state.territory_service = territory_service
        app.state.urban_evaluation_service = urban_evaluation_service

        app.state.query_service = QueryService(
            app.state.geocoding_service,
            ollama,
            territory_service,
            urban_evaluation_service,
        )

        yield

    finally:
        if ollama is not None:
            await ollama.close()

        if usig is not None:
            await usig.close()

        await close_pool()


app = FastAPI(
    title=settings.project_name,
    version=settings.app_version,
    lifespan=lifespan,
    docs_url="/docs" if settings.docs_enabled else None,
    redoc_url="/redoc" if settings.docs_enabled else None,
    openapi_url="/openapi.json" if settings.docs_enabled else None,
)


allowed_hosts = settings.allowed_host_list()

if allowed_hosts:
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=allowed_hosts,
    )

app.add_middleware(
    GZipMiddleware,
    minimum_size=1000,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list(),
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "X-Request-ID",
    ],
    expose_headers=[
        "X-Request-ID",
        "X-Process-Time-ms",
    ],
)


@app.middleware("http")
async def security_and_request_context(
    request: Request,
    call_next,
) -> Response:
    raw_id = request.headers.get("x-request-id")

    try:
        request_id = (
            uuid.UUID(raw_id)
            if raw_id
            else uuid.uuid4()
        )
    except ValueError:
        return Response(
            content='{"detail":"invalid_request_id"}',
            status_code=400,
            media_type="application/json",
        )

    request.state.request_id = request_id

    start = time.perf_counter()

    response = await call_next(request)

    elapsed_ms = (
        time.perf_counter() - start
    ) * 1000

    logger.info(
        "http method=%s path=%s status=%s duration_ms=%.1f request_id=%s",
        request.method,
        request.url.path,
        response.status_code,
        elapsed_ms,
        request_id,
    )

    response.headers["X-Request-ID"] = str(request_id)
    response.headers["X-Process-Time-ms"] = f"{elapsed_ms:.1f}"

    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = (
        "camera=(), microphone=(), geolocation=()"
    )

    return response


app.include_router(router)