"""Punto de entrada FastAPI y composición de dependencias compartidas por proceso."""

import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.gzip import GZipMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import JSONResponse, Response

from app.api.routes import router
from app.core.config import settings
from app.core.database import async_pool, close_pool, open_pool
from app.core.logging import configure_logging
from app.core.rate_limit import SlidingWindowRateLimiter
from app.integrations.ai.factory import build_providers
from app.integrations.usig import USIGClient
from app.rag.assistant import AssistantService
from app.repositories.activity import ActivityRepository
from app.repositories.activity_tramite_mappings import ActivityTramiteMappingRepository
from app.repositories.conversations import ConversationRepository
from app.repositories.document_extractions import DocumentExtractionRepository
from app.repositories.queries import QueryRepository
from app.repositories.rag import RagRepository
from app.repositories.sources import SourceRepository
from app.repositories.territory import TerritoryRepository
from app.repositories.urban_uses import UrbanUseRuleRepository
from app.services.case_file import CaseFileService
from app.services.chat import ChatService
from app.services.document_extraction import DocumentExtractionService
from app.services.geocoding import GeocodingService
from app.services.input_interpreter import InputInterpreterService
from app.services.llm_budget import LLMBudget
from app.services.procedures import ProcedureService
from app.services.territory import TerritoryService
from app.services.territory_flow import TerritoryFlowService
from app.services.urban_evaluation import UrbanEvaluationService

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging(settings.log_level)

    usig: USIGClient | None = None
    ai_clients: list = []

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

        # IA (opcional): sin proveedor configurado, el flujo determinista sigue igual.
        llm, embeddings = build_providers(settings)
        ai_clients = list({id(c): c for c in (llm, embeddings) if c is not None}.values())
        app.state.llm = llm
        app.state.embeddings = embeddings

        # Application services
        app.state.usig = usig

        app.state.geocoding_service = GeocodingService(
            usig,
        )

        territory_repository = TerritoryRepository(app.state.db_pool)
        territory_service = TerritoryService(
            territory_repository,
            geometry_source_path=settings.parcel_geometry_source_path,
            geometry_source_layer=settings.parcel_geometry_source_layer,
            geometry_source_version_id=settings.parcel_geometry_source_version_id,
            cache_geometry_on_resolve=settings.parcel_geometry_cache_on_resolve,
        )
        urban_use_rule_repository = UrbanUseRuleRepository(app.state.db_pool)

        activity_repository = ActivityRepository()
        urban_evaluation_service = UrbanEvaluationService(
            activity_repository,
            urban_use_rule_repository,
        )

        app.state.territory_repository = territory_repository
        app.state.activity_repository = activity_repository
        app.state.territory_service = territory_service
        app.state.urban_evaluation_service = urban_evaluation_service
        source_repository = SourceRepository()
        app.state.source_repository = source_repository
        app.state.territory_flow_service = TerritoryFlowService(
            app.state.geocoding_service,
            territory_service,
            urban_evaluation_service,
            activities=activity_repository,
            mappings=ActivityTramiteMappingRepository(),
            procedures=ProcedureService(),
            sources=source_repository,
            queries=QueryRepository(),
            input_interpreter=InputInterpreterService(llm, model=settings.gemini_extract_model),
            input_interpreter_enabled=settings.ai_input_interpreter_enabled and llm is not None,
            input_interpreter_timeout_seconds=settings.ai_input_interpreter_timeout_seconds,
        )
        app.state.rag_repository = RagRepository()
        app.state.assistant_service = AssistantService(
            settings, llm, embeddings, rag=app.state.rag_repository
        )
        app.state.chat_service = ChatService(
            settings, llm,
            territory_flow=app.state.territory_flow_service,
            assistant=app.state.assistant_service,
            activities=activity_repository,
        )
        extractions_repo = DocumentExtractionRepository()
        app.state.case_file_service = CaseFileService(
            settings,
            chat=app.state.chat_service,
            extraction=DocumentExtractionService(
                settings, llm, repository=extractions_repo,
                budget=LLMBudget(settings, conversations=ConversationRepository()),
            ),
            extractions_repo=extractions_repo,
            geocoding=app.state.geocoding_service,
        )

        yield

    finally:
        for client in ai_clients:
            await client.close()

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


def _error_payload(request: Request, code: str, message: str, details=None) -> dict:
    request_id = getattr(getattr(request, "state", None), "request_id", None)
    payload = {
        "error": {
            "code": code,
            "message": message,
            "request_id": str(request_id) if request_id else None,
        }
    }
    if details is not None:
        payload["error"]["details"] = details
    return payload


@app.exception_handler(StarletteHTTPException)
async def handle_http_exception(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    detail = exc.detail
    # Preserve the safe, stable reason from explicit HTTPException responses too.
    # Previously string details were discarded, leaving a generic 422/503 that
    # was difficult to debug from Swagger or the Frontend.
    details = detail if isinstance(detail, (dict, list)) else ({"reason": detail} if isinstance(detail, str) and exc.status_code < 500 else None)
    detail_code = detail.get("code") if isinstance(detail, dict) else None
    if detail_code:
        code = str(detail_code).upper()
    else:
        code = {
            400: "BAD_REQUEST", 401: "UNAUTHORIZED", 403: "FORBIDDEN",
            404: "NOT_FOUND", 409: "CONFLICT", 413: "REQUEST_TOO_LARGE",
            422: "VALIDATION_ERROR", 429: "RATE_LIMITED", 502: "UPSTREAM_ERROR",
            503: "SERVICE_UNAVAILABLE",
        }.get(exc.status_code, "HTTP_ERROR")
    message = {
        "BAD_REQUEST": "La solicitud no es válida.",
        "INPUT_REQUIRED": "Falta información para iniciar la consulta.",
        "NOT_FOUND": "No se encontró el recurso solicitado.",
        "VALIDATION_ERROR": "Hay campos faltantes o inválidos en la solicitud.",
        "INVALID_INPUT": "No pudimos interpretar alguno de los datos ingresados.",
        "ADDRESS_NOT_FOUND": "No se encontró la dirección en el servicio de normalización.",
        "REQUEST_TOO_LARGE": "La solicitud supera el tamaño permitido.",
        "RATE_LIMITED": "El servicio está ocupado; reintentá más tarde.",
        "UPSTREAM_ERROR": "Un servicio externo no pudo completar la operación.",
        "SERVICE_UNAVAILABLE": "El servicio no está disponible temporalmente.",
        "DATABASE_SCHEMA_INCOMPATIBLE": "La base de datos no tiene el esquema requerido.",
        "DATABASE_CORE_SCHEMA_INCOMPATIBLE": "La base de datos no tiene el esquema requerido.",
        "ENDPOINT_RETIRED": "Este endpoint fue retirado; consultá el endpoint que lo reemplaza.",
        "PARCEL_NOT_FOUND": "No se encontró la parcela solicitada.",
        "QUERY_RUN_NOT_FOUND": "No se encontró la consulta indicada.",
    }.get(code, "No pudimos completar la solicitud.")
    return JSONResponse(status_code=exc.status_code, content=_error_payload(request, code, message, details))


@app.exception_handler(RequestValidationError)
async def handle_validation_exception(request: Request, exc: RequestValidationError) -> JSONResponse:
    # No devolver el valor input, para no replicar direcciones ni otros datos ingresados.
    errors = [
        {
            "location": list(item.get("loc", ())),
            "type": item.get("type"),
            "message": item.get("msg"),
            "hint": (
                "El cuerpo no es JSON válido. Revisá comillas, llaves y comas; JSON no admite coma final."
                if item.get("type") == "json_invalid"
                else "El campo es obligatorio o falta en el cuerpo de la solicitud."
                if item.get("type") == "missing"
                else "El campo no está definido en este endpoint. Revisá los nombres admitidos en /docs."
                if item.get("type") == "extra_forbidden"
                else "Revisá el tipo, formato y restricciones del campo indicado."
            ),
        }
        for item in exc.errors()
    ]
    return JSONResponse(
        status_code=422,
        content=_error_payload(request, "VALIDATION_ERROR", "Hay campos faltantes o inválidos en la solicitud.", {"fields": errors}),
    )


@app.exception_handler(Exception)
async def handle_unexpected_exception(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("unhandled_exception request_id=%s", getattr(request.state, "request_id", None))
    return JSONResponse(
        status_code=500,
        content=_error_payload(request, "INTERNAL_ERROR", "No pudimos completar la solicitud."),
    )


rate_limiter = SlidingWindowRateLimiter(
    limits_per_minute={
        "territory": settings.rate_limit_territory_per_minute,
        "assistant": settings.rate_limit_assistant_per_minute,
        "chat": settings.rate_limit_chat_per_minute,
        "case_files": settings.rate_limit_case_files_per_minute,
    },
    default_per_minute=settings.rate_limit_default_per_minute,
    trusted_proxy_hops=settings.trusted_proxy_hops,
    proxy_secret=settings.frontend_proxy_key(),
)
app.state.rate_limiter = rate_limiter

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
        return JSONResponse(
            content={"error": {"code": "INVALID_REQUEST_ID", "message": "El encabezado X-Request-ID debe ser un UUID válido.", "request_id": None}},
            status_code=400,
        )

    request.state.request_id = request_id

    # Carga de documentos del expediente: se corta antes de leer el cuerpo si declara más del límite
    # (el resto de las rutas solo recibe JSON chico con max_length por campo).
    if request.method == "POST" and request.url.path.endswith("/documents"):
        declared = request.headers.get("content-length")
        if declared and declared.isdigit() and int(declared) > settings.case_file_max_upload_bytes + 64 * 1024:
            return JSONResponse(
                status_code=413,
                content=_error_payload(request, "FILE_TOO_LARGE", "El archivo supera el tamaño permitido (4 MB)."),
            )

    limiter = getattr(request.app.state, "rate_limiter", None)
    if settings.rate_limit_enabled and limiter is not None:
        decision = limiter.check(request)
        if decision is not None and not decision.allowed:
            logger.warning(
                "rate_limited path=%s request_id=%s", request.url.path, request_id
            )
            return JSONResponse(
                status_code=429,
                content=_error_payload(
                    request,
                    "RATE_LIMITED",
                    "Demasiadas solicitudes. Esperá unos segundos y reintentá.",
                    {"retry_after_seconds": decision.retry_after_seconds, "limit_per_minute": decision.limit},
                ),
                headers={
                    "Retry-After": str(decision.retry_after_seconds),
                    "X-Request-ID": str(request_id),
                },
            )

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


# CORS se registra al final para quedar como capa más externa: así también
# las respuestas generadas por el middleware anterior (p. ej. 429) llevan sus headers.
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


app.include_router(router)