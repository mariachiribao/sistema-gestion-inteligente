"""Rutas HTTP v1: validación de entrada y traducción de errores a HTTP."""

import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, Response, UploadFile
from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator, model_validator

from app.api.sources_helper import procedure_source_ids, territory_source_ids
from app.core.config import settings
from app.integrations.usig import USIGClientError
from app.rag.assistant import QueryRunNotFoundError
from app.services.case_file import TOKEN_HEADER as CASE_TOKEN_HEADER
from app.services.case_file import CaseFileError
from app.services.case_flow import load_flow
from app.services.chat import ConversationNotFoundError
from app.services.geocoding import AddressNotFoundError

logger = logging.getLogger(__name__)

class ApiErrorDetails(BaseModel):
    code: str
    message: str
    request_id: str | None = None
    details: Any | None = None


class ApiErrorResponse(BaseModel):
    """Formato estable utilizado por los handlers globales de main.py."""
    error: ApiErrorDetails


router = APIRouter(prefix="/api/v1")


class RequestModel(BaseModel):
    """Contrato HTTP tolerante con entradas del frontend y números finitos.

    Los campos desconocidos (p. ej. estado visual del formulario) no deben
    romper el flujo. La respuesta funcional indicará qué dato falta cuando no
    se pueda iniciar una resolución.
    """

    model_config = ConfigDict(extra="ignore", allow_inf_nan=False)


class GeocodingRequest(RequestModel):
    address: str = Field(
        min_length=3,
        max_length=250,
    )

    @field_validator("address")
    @classmethod
    def clean_address(cls, value: str) -> str:
        cleaned = " ".join(value.split())
        if len(cleaned) < 3:
            raise ValueError("La dirección debe tener al menos 3 caracteres después de normalizar espacios.")
        return cleaned


class PremisesDeclaration(BaseModel):
    """Datos del local declarados por la persona (condiciones de la vía exprés, F-03 art. 23 a).

    Todos opcionales: sin dato, la condición queda como "a verificar por la persona".
    """

    model_config = ConfigDict(extra="ignore")
    has_mezzanine: bool | None = None
    location_type: Literal[
        "ninguna", "galeria", "centro_comercial", "paseo_compras", "mercado", "patio_gastronomico",
        "estacion_subte", "estacion_tren", "aeropuerto", "complejo_comercial",
    ] | None = None
    accessibility_compliant: bool | None = None
    sells_excluded_products: bool | None = None
    requires_specific_regime: bool | None = None
    is_ph: bool | None = None


class TerritoryResolutionRequest(RequestModel):
    """Entrada amigable: dirección + actividad bastan; el resto es opcional."""

    model_config = ConfigDict(
        extra="ignore",
        allow_inf_nan=False,
        json_schema_extra={
            "examples": [
                {"activity": "Cafetería", "address": "Corrientes 2500"},
                {"rubro": "Cafetería", "direccion": "Corrientes 2500"},
            ]
        },
    )
    query: str | None = Field(default=None, max_length=4000)
    activity: str | None = Field(default=None, max_length=200)
    activity_code: str | None = Field(default=None, max_length=40)
    address: str | None = Field(default=None, max_length=250)
    confirm_activity: bool = False
    include_geometry: bool = False
    surface_m2: float | None = Field(default=None, gt=0)
    street_width_m: float | None = Field(default=None, gt=0)
    frontage_m: float | None = Field(default=None, gt=0)
    premises: PremisesDeclaration | None = None

    @model_validator(mode="before")
    @classmethod
    def accept_common_frontend_names(cls, value: Any) -> Any:
        if not isinstance(value, dict):
            return value
        data = dict(value)
        aliases = {
            "activity": ("actividad", "rubro", "commercial_activity"),
            "address": ("direccion", "domicilio", "commercial_address"),
            "activity_code": ("codigo_actividad", "activityCode"),
            "query": ("consulta", "question"),
        }
        for canonical, alternatives in aliases.items():
            current = data.get(canonical)
            if canonical not in data or current is None or (isinstance(current, str) and not current.strip()):
                for alternative in alternatives:
                    candidate = data.get(alternative)
                    if candidate is not None and not (isinstance(candidate, str) and not candidate.strip()):
                        data[canonical] = candidate
                        break
        # Muchos formularios serializan controles opcionales vacíos como "".
        # Tratarlo como no informado evita 422 cuando actividad y dirección sí existen.
        for optional_number in ("surface_m2", "street_width_m", "frontage_m"):
            candidate = data.get(optional_number)
            if isinstance(candidate, str) and not candidate.strip():
                data[optional_number] = None
        for optional_bool in ("include_geometry", "confirm_activity"):
            candidate = data.get(optional_bool)
            if isinstance(candidate, str) and not candidate.strip():
                data[optional_bool] = False
        return data

    @field_validator("query", "activity", "activity_code", "address")
    @classmethod
    def clean_optional_text(
        cls,
        value: str | None,
        info: ValidationInfo,
    ) -> str | None:
        if value is None:
            return None
        cleaned = " ".join(value.split())
        # La ausencia se resuelve como estado funcional (needs_activity / needs_address),
        # no como un error HTTP por un campo vacío proveniente del formulario.
        return cleaned or None


class UrbanEvaluationRequest(RequestModel):
    activity: str = Field(min_length=2, max_length=200)
    address: str | None = Field(default=None, min_length=3, max_length=250)
    smp: str | None = Field(default=None, max_length=100)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    surface_m2: float | None = Field(default=None, gt=0)
    street_width_m: float | None = Field(default=None, gt=0)
    frontage_m: float | None = Field(default=None, gt=0)

    @field_validator("activity")
    @classmethod
    def clean_activity(cls, value: str) -> str:
        cleaned = " ".join(value.split())
        if len(cleaned) < 2:
            raise ValueError("La actividad debe tener al menos 2 caracteres después de normalizar espacios.")
        return cleaned

    @field_validator("address", "smp")
    @classmethod
    def clean_optional_text(cls, value: str | None, info: ValidationInfo) -> str | None:
        if value is None:
            return None
        cleaned = " ".join(value.split())
        if not cleaned:
            return None
        if info.field_name == "address" and len(cleaned) < 3:
            raise ValueError("La dirección debe tener al menos 3 caracteres después de normalizar espacios.")
        return cleaned


class AssistantRequest(RequestModel):
    """Pregunta sobre una consulta de POST /territory (su trace.query_run_id).

    La conversación previa se lee del servidor (preguntas anteriores sobre la misma consulta):
    no se acepta historial del cliente, que podría falsificar turnos del asistente.
    """

    model_config = ConfigDict(
        extra="ignore",
        json_schema_extra={"examples": [{
            "query_run_id": "<trace.query_run_id de /territory>",
            "question": "¿Qué trámite tengo que hacer y dónde?",
        }]},
    )
    query_run_id: uuid.UUID
    question: str = Field(min_length=2, max_length=settings.assistant_max_question_chars)

    @field_validator("question")
    @classmethod
    def clean_question(cls, value: str) -> str:
        cleaned = " ".join(value.split())
        if len(cleaned) < 2:
            raise ValueError("La pregunta no puede estar vacía.")
        return cleaned


class ChatChoice(RequestModel):
    option_id: str = Field(min_length=1, max_length=40)


class ChatRequest(RequestModel):
    """Mensaje del chat. El historial lo guarda el servidor: no se acepta del cliente."""

    model_config = ConfigDict(
        extra="ignore",
        json_schema_extra={"examples": [
            {"conversation_id": None, "message": "quiero abrir una cafeteria en av corrientes 2500"},
            {"conversation_id": "<conversation_id>", "message": "", "choice": {"option_id": "1.5.3"}},
        ]},
    )
    conversation_id: uuid.UUID | None = None
    message: str = Field(default="", max_length=settings.assistant_max_question_chars)
    choice: ChatChoice | None = None

    @field_validator("message", mode="before")
    @classmethod
    def clean_message(cls, value: Any) -> str:
        return " ".join(str(value or "").split())

    @model_validator(mode="after")
    def message_or_choice(self) -> "ChatRequest":
        if not self.message and self.choice is None:
            raise ValueError("Enviá un mensaje o una opción elegida.")
        return self


def _request_id(request: Request) -> uuid.UUID:
    return request.state.request_id


async def _source_versions_for_territory(request: Request, data: dict[str, Any]) -> list[dict[str, Any]]:
    """Adjunta los metadatos disponibles sin asumir que toda tabla contextual existe."""
    source_ids = territory_source_ids(data)
    if not source_ids:
        return []
    return await request.app.state.source_repository.get_versions(source_ids)


async def _assistant_corpus_status(request: Request, embeddings: Any) -> dict[str, Any]:
    if embeddings is None:
        return {"ready": False, "reason": "embedding_provider_not_configured"}
    try:
        status = await request.app.state.rag_repository.corpus_status(embeddings.provider_name, embeddings.model)
    except Exception:  # noqa: BLE001 - /ready informa, no falla por una capacidad opcional
        logger.exception("assistant corpus status failed")
        return {"ready": False, "reason": "corpus_status_unavailable"}
    return status


@router.get("/health")
async def health() -> dict[str, str]:
    return {
        "status": "ok",
        "version": settings.app_version,
    }


@router.get("/ready")
async def ready(request: Request) -> dict[str, Any]:
    pool = request.app.state.db_pool
    try:
        async with pool.connection() as conn, conn.cursor() as cur:
            await cur.execute("SELECT 1")
            await cur.fetchone()
        capabilities = await request.app.state.territory_repository.schema_capabilities()
        # Core territorial data are required. Geometry, detailed procedures,
        # Anexo II mappings, and audit columns are reported as capabilities: a
        # missing optional table must not prevent the deterministic flow from
        # serving a useful partial response.
        core_ok = (
            capabilities.get("parcel_identity", {}).get("available", False)
            and capabilities.get("administrative_data", False)
            and capabilities.get("urban_rules", False)
        )
        expose_details = settings.app_env != "production"
        if not core_ok:
            detail: dict[str, Any] = {"code": "database_core_schema_incompatible"}
            if expose_details:
                detail["capabilities"] = capabilities
            raise HTTPException(status_code=503, detail=detail)
        optional_capabilities = (
            "geometry", "special_districts", "land_use", "activity_tramite_mappings",
            "procedure_detail_schema", "structured_query_audit",
        )
        degraded = [name for name in optional_capabilities if not capabilities.get(name)]
        if settings.rag_enabled:
            # Asistente activado: el corpus debe estar cargado y con todos sus embeddings.
            embeddings = getattr(request.app.state, "embeddings", None)
            corpus = await _assistant_corpus_status(request, embeddings)
            capabilities["assistant_corpus"] = corpus
            if not corpus.get("ready"):
                degraded.append("assistant_corpus")
        payload: dict[str, Any] = {
            "status": "ready",
            "degraded": bool(degraded),
            "degraded_capabilities": degraded,
        }
        if expose_details:
            # Detalle interno del esquema: solo fuera de producción (diagnóstico local/staging).
            payload["schema_capabilities"] = capabilities
        return payload
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=503, detail="database_unavailable") from exc


@router.post(
    "/geocoding",
    summary="Geocodificar una dirección (auxiliar)",
    description="Endpoint de diagnóstico/integración. El flujo principal ya incluye geocodificación.",
)
async def geocode(
    body: GeocodingRequest,
    request: Request,
) -> dict[str, Any]:
    try:
        service = request.app.state.geocoding_service

        result = await service.geocode(body.address)

        payload = result.to_dict()
        payload["usig_map_url"] = service.map_url(result)
        payload["request_id"] = str(_request_id(request))
        payload["generated_at"] = datetime.now(timezone.utc).isoformat()
        source_ids = {int(result.source_version_id)} if result.source_version_id is not None else set()
        payload["sources"] = await request.app.state.source_repository.get_versions(source_ids) if source_ids else []
        payload["status"] = "resolved" if result.latitude is not None and result.longitude is not None else "partial"
        return payload

    except AddressNotFoundError as exc:
        raise HTTPException(status_code=404, detail={"code": "ADDRESS_NOT_FOUND", "reason": str(exc)}) from exc

    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail={"code": "INVALID_INPUT", "reason": str(exc)},
        ) from exc

    except USIGClientError as exc:
        raise HTTPException(
            status_code=502,
            detail="geocoding_failed",
        ) from exc


@router.post(
    "/territory",
    summary="Resolver consulta territorial completa (determinista)",
    description=(
        "Endpoint principal del MVP: actividad + dirección → USIG → parcela/SMP → "
        "contexto territorial → compatibilidad → mapping/trámites → fuentes y advertencias. "
        "No invoca IA. Los estados parciales son resultados funcionales, no errores HTTP. "
        "La superficie, el ancho de calle, el frente y la geometría son opcionales."
    ),
    responses={
        404: {"model": ApiErrorResponse, "description": "USIG no pudo identificar la dirección ingresada."},
        422: {"model": ApiErrorResponse, "description": "Entrada inválida o dirección con formato no interpretable."},
        502: {"model": ApiErrorResponse, "description": "USIG u otro proveedor externo no está disponible."},
        503: {"model": ApiErrorResponse, "description": "La API o la base necesaria para procesar la consulta no está disponible."},
    },
)
async def resolve_territory_flow(
    body: TerritoryResolutionRequest,
    request: Request,
) -> dict[str, Any]:
    if not any((body.query, body.activity, body.activity_code, body.address)):
        raise HTTPException(
            status_code=422,
            detail={
                "code": "INPUT_REQUIRED",
                "reason": "Indicá al menos una actividad, un código de actividad, una dirección o una consulta.",
                "expected": ["activity", "activity_code", "address", "query"],
            },
        )
    # `activity` is the human-facing input. `activity_code` is optional; when both
    # are supplied the flow verifies that they refer to the same catalog record.
    # Do not reject the whole request at the HTTP layer.
    try:
        return await request.app.state.territory_flow_service.resolve(
            query=body.query,
            activity_input=body.activity,
            activity_code=body.activity_code,
            address_input=body.address,
            confirm_activity=body.confirm_activity,
            request_id=_request_id(request),
            include_geometry=body.include_geometry,
            surface_m2=body.surface_m2,
            street_width_m=body.street_width_m,
            frontage_m=body.frontage_m,
            premises=body.premises.model_dump(exclude_none=True) if body.premises else None,
        )
    except AddressNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail={"code": "ADDRESS_NOT_FOUND", "reason": str(exc)},
        ) from exc
    except USIGClientError as exc:
        raise HTTPException(status_code=502, detail="geocoding_provider_unavailable") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail={"code": "INVALID_INPUT", "reason": str(exc)}) from exc
    except Exception as exc:
        logger.exception("Territory flow failed request_id=%s", _request_id(request))
        raise HTTPException(status_code=503, detail="territory_resolution_unavailable") from exc


@router.get(
    "/territory",
    deprecated=True,
    summary="(Compatibilidad) Recuperar contexto por SMP/coordenadas",
    description="Para la consulta inicial del frontend, preferir POST /api/v1/territory.",
)
async def territory(
    request: Request,
    smp: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    include_geometry: bool = False,
) -> dict[str, Any]:
    if (latitude is None) != (longitude is None):
        raise HTTPException(status_code=422, detail="latitude_and_longitude_must_be_provided_together")
    if not smp and latitude is None:
        raise HTTPException(status_code=422, detail="smp_or_coordinates_required")

    try:
        # SMP has priority if it resolves. Coordinates are still passed so they
        # can recover the parcel when the SMP is absent/invalid/not present in DB.
        data = await request.app.state.territory_service.resolve(
            {"smp": smp, "latitude": latitude, "longitude": longitude},
            include_geometry=include_geometry,
        )
        source_ids = territory_source_ids(data)
        data["sources"] = await request.app.state.source_repository.get_versions(source_ids) if source_ids else []
        data["request_id"] = str(_request_id(request))
        data["generated_at"] = datetime.now(timezone.utc).isoformat()
        data["resolution_status"] = data.get("resolution_status", "not_resolved")
        matched_parcel = data.get("parcel") or {}
        data["status"] = (
            "resolved"
            if data["resolution_status"] == "resolved"
            and matched_parcel.get("match_method") != "postgis_nearest_within_threshold"
            else "partial"
        )
        return data
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

@router.get("/territory/postgis-check", include_in_schema=False)
async def postgis_check(
    request: Request,
    latitude: float = Query(ge=-90, le=90),
    longitude: float = Query(ge=-180, le=180),
) -> dict[str, Any]:
    if settings.app_env == "production":
        raise HTTPException(
            status_code=404,
            detail="not_found",
        )

    repository = request.app.state.territory_repository

    return await repository.postgis_point_check(
        latitude=latitude,
        longitude=longitude,
    )



@router.post(
    "/territory/evaluate",
    deprecated=True,
    summary="(Compatibilidad) Evaluar actividad sobre un localizador ya disponible",
    description="Para el flujo completo nuevo, preferir POST /api/v1/territory.",
)
async def evaluate_territory_use(
    body: UrbanEvaluationRequest,
    request: Request,
) -> dict[str, Any]:
    if (body.latitude is None) != (body.longitude is None):
        raise HTTPException(status_code=422, detail="latitude_and_longitude_must_be_provided_together")
    has_coordinates = body.latitude is not None and body.longitude is not None
    locator_count = int(bool(body.address)) + int(bool(body.smp)) + int(has_coordinates)
    if locator_count != 1:
        raise HTTPException(status_code=422, detail="provide_exactly_one_locator_address_smp_or_coordinates")

    service = request.app.state.urban_evaluation_service
    try:
        if body.address:
            location = await request.app.state.geocoding_service.geocode(body.address)
            territory_data = await request.app.state.territory_service.resolve(location, include_geometry=False)
        else:
            location = None
            territory_data = await request.app.state.territory_service.resolve(
                {"smp": body.smp, "latitude": body.latitude, "longitude": body.longitude},
                include_geometry=False,
            )
        urban_rule = (territory_data.get("urban_rules") or [None])[0]
        result = await service.evaluate(
            body.activity, urban_rule, surface_m2=body.surface_m2,
            street_width_m=body.street_width_m, frontage_m=body.frontage_m,
        )
    except AddressNotFoundError as exc:
        raise HTTPException(status_code=404, detail={"code": "ADDRESS_NOT_FOUND", "reason": str(exc)}) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail={"code": "INVALID_INPUT", "reason": str(exc)}) from exc
    except USIGClientError as exc:
        raise HTTPException(status_code=502, detail="geocoding_provider_unavailable") from exc

    source_ids = territory_source_ids({**territory_data, "urban_rules": [urban_rule] if urban_rule else []})
    if location and location.source_version_id is not None:
        source_ids.add(int(location.source_version_id))
    source_ids.update(
        int(item["source_version_id"]) for item in result.get("evaluations", [])
        if item.get("source_version_id") is not None
    )
    result["request_id"] = str(_request_id(request))
    result["generated_at"] = datetime.now(timezone.utc).isoformat()
    result["input"] = {
        "activity": body.activity, "address": body.address, "smp": body.smp,
        "latitude": body.latitude, "longitude": body.longitude,
        "surface_m2": body.surface_m2, "street_width_m": body.street_width_m,
        "frontage_m": body.frontage_m,
    }
    result["location"] = ({
        "address_input": location.input_address, "address_normalized": location.normalized_address,
        "latitude": location.latitude, "longitude": location.longitude, "smp": location.smp,
        "source_version_id": location.source_version_id, "warnings": location.warnings,
    } if location else None)
    result["territory"] = territory_data
    result["sources"] = await request.app.state.source_repository.get_versions(source_ids) if source_ids else []
    result["warnings"] = list(dict.fromkeys(territory_data.get("warnings", []) + (location.warnings if location else [])))
    return result

@router.post(
    "/queries",
    deprecated=True,
    include_in_schema=False,
    status_code=410,
    summary="(Retirado) Consulta heredada",
)
async def query_retired() -> None:
    """Retirado en v0.4.0. Se conserva la ruta para devolver un 410 explicativo."""
    raise HTTPException(
        status_code=410,
        detail={
            "code": "ENDPOINT_RETIRED",
            "reason": "POST /api/v1/queries fue retirado. Usá POST /api/v1/territory y, para preguntas, POST /api/v1/assistant.",
        },
    )


@router.post(
    "/assistant",
    summary="Asistente: preguntas de seguimiento con fuentes citadas",
    description=(
        "Responde sobre una consulta de POST /territory usando solo el contexto determinista del caso "
        "y fragmentos recuperados del corpus normativo, con citas validadas. Estados: ok, no_evidence "
        "(sin respaldo: no se llama al modelo), unsupported (respuesta sin citas verificables, no se muestra) "
        "y unavailable (IA o corpus no disponibles, o cuota agotada)."
    ),
    responses={
        404: {"model": ApiErrorResponse, "description": "El query_run_id no corresponde a una consulta territorial."},
        422: {"model": ApiErrorResponse, "description": "Pregunta vacía o demasiado larga, historial inválido."},
        429: {"model": ApiErrorResponse, "description": "Límite de solicitudes por IP."},
    },
)
async def assistant(body: AssistantRequest, request: Request) -> dict[str, Any]:
    service = request.app.state.assistant_service
    try:
        result = await service.answer(
            query_run_id=body.query_run_id,
            question=body.question,
            request_id=_request_id(request),
        )
    except QueryRunNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail={"code": "QUERY_RUN_NOT_FOUND", "reason": "Usá el trace.query_run_id devuelto por POST /api/v1/territory."},
        ) from exc
    except Exception as exc:
        logger.exception("Assistant failed request_id=%s", _request_id(request))
        raise HTTPException(status_code=503, detail="assistant_unavailable") from exc
    payload: dict[str, Any] = {
        "status": result.status,
        "answer": result.answer,
        "citations": result.citations,
        "sources": result.sources,
        "warnings": result.warnings,
        "model": result.model,
        "query_run_id": str(result.query_run_id) if result.query_run_id else None,
        "parent_query_run_id": str(body.query_run_id),
        "trace": {"persistence_status": result.persistence_status, "latency_ms": result.latency_ms},
        "request_id": str(_request_id(request)),
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
    if result.retry_after_seconds:
        payload["retry_after_seconds"] = round(result.retry_after_seconds)
    return payload


@router.post(
    "/chat",
    summary="Chat conversacional: reúne los datos del caso, lo evalúa y responde con fuentes",
    description=(
        "La IA conduce la conversación a partir de un estado determinista (datos validados, faltantes y "
        "opciones válidas). El resultado del caso es el de POST /territory; las preguntas con el caso listo "
        "se responden con el asistente (RAG, citas validadas). Contrato: docs/api/CHAT.md."
    ),
    responses={
        404: {"model": ApiErrorResponse, "description": "conversation_id inexistente."},
        422: {"model": ApiErrorResponse, "description": "Mensaje vacío sin opción, demasiado largo o UUID inválido."},
        429: {"model": ApiErrorResponse, "description": "Límite de solicitudes por IP."},
        503: {"model": ApiErrorResponse, "description": "Chat deshabilitado o servicio no disponible."},
    },
)
async def chat(body: ChatRequest, request: Request) -> dict[str, Any]:
    if not settings.chat_enabled:
        raise HTTPException(status_code=503, detail={"code": "CHAT_DISABLED", "reason": "El chat no está habilitado."})
    try:
        return await request.app.state.chat_service.handle(
            conversation_id=body.conversation_id,
            message=body.message,
            choice_option_id=body.choice.option_id if body.choice else None,
            request_id=_request_id(request),
        )
    except ConversationNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail={"code": "CONVERSATION_NOT_FOUND", "reason": "Empezá una conversación nueva con conversation_id null."},
        ) from exc
    except Exception as exc:
        logger.exception("Chat failed request_id=%s", _request_id(request))
        raise HTTPException(status_code=503, detail="chat_unavailable") from exc


@router.get("/chat/{conversation_id}", summary="Turnos y último caso de una conversación (restaurar el chat)")
async def chat_history(conversation_id: uuid.UUID, request: Request) -> dict[str, Any]:
    if not settings.chat_enabled:
        raise HTTPException(status_code=503, detail={"code": "CHAT_DISABLED", "reason": "El chat no está habilitado."})
    try:
        return await request.app.state.chat_service.history(conversation_id)
    except ConversationNotFoundError as exc:
        raise HTTPException(status_code=404, detail={"code": "CONVERSATION_NOT_FOUND", "reason": "No existe."}) from exc
    except Exception as exc:
        logger.exception("Chat history failed request_id=%s", _request_id(request))
        raise HTTPException(status_code=503, detail="chat_unavailable") from exc


# ---------------------------------------------------------------------------- expediente simulado
class DocumentChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    corrections: dict[str, str | float | bool | None] = Field(default_factory=dict)
    confirm: bool = False


class HolderInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["humana", "juridica"] | None = None
    nombre: str | None = Field(default=None, max_length=120)
    apellido: str | None = Field(default=None, max_length=120)
    dni: str | None = Field(default=None, max_length=12)
    cuit: str | None = Field(default=None, max_length=14)


class CaseFileUpdate(BaseModel):
    """Cambios del expediente. Los datos del local y la superficie son los mismos del caso (chat)."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    holder: HolderInput | None = None
    premises: PremisesDeclaration | None = None
    surface_m2: float | None = Field(default=None, gt=0, le=1_000_000)
    declarations: dict[str, bool] = Field(default_factory=dict)
    stage_acks: dict[str, bool] = Field(default_factory=dict)
    documents: dict[str, DocumentChange] = Field(default_factory=dict)


def _case_files_service(request: Request):
    if not settings.case_files_enabled:
        raise HTTPException(status_code=503, detail={"code": "CASE_FILES_DISABLED", "reason": "La simulación no está habilitada."})
    return request.app.state.case_file_service


def _case_file_error(exc: CaseFileError) -> HTTPException:
    detail: dict[str, Any] = {"code": exc.code, "reason": exc.reason}
    if exc.details:
        detail.update(exc.details)
    return HTTPException(status_code=exc.status, detail=detail)


@router.get("/flows/{flow_id}", summary="Definición del trámite simulado (pasos con fuente, documentos, costo)")
async def get_flow(flow_id: str) -> dict[str, Any]:
    try:
        flow = load_flow(flow_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail={"code": "FLOW_NOT_FOUND", "reason": "No existe ese flujo."}) from exc
    return flow.model_dump(exclude={"rules"}) | {"rules": [r.model_dump() for r in flow.rules]}


@router.post(
    "/chat/{conversation_id}/case-file",
    status_code=201,
    summary="Iniciar el expediente simulado del caso (devuelve el token de acceso una sola vez)",
)
async def create_case_file(conversation_id: uuid.UUID, request: Request) -> dict[str, Any]:
    service = _case_files_service(request)
    try:
        return await service.create(conversation_id)
    except CaseFileError as exc:
        raise _case_file_error(exc) from exc


@router.get("/case-files/{conversation_id}", summary="Vista del expediente simulado")
async def get_case_file(conversation_id: uuid.UUID, request: Request) -> dict[str, Any]:
    service = _case_files_service(request)
    try:
        return await service.get(conversation_id, request.headers.get(CASE_TOKEN_HEADER))
    except CaseFileError as exc:
        raise _case_file_error(exc) from exc


@router.patch("/case-files/{conversation_id}", summary="Cargar datos, confirmar o corregir lo leído, declaraciones y checklist")
async def update_case_file(conversation_id: uuid.UUID, body: CaseFileUpdate, request: Request) -> dict[str, Any]:
    service = _case_files_service(request)
    payload = body.model_dump(exclude_none=True)
    if body.premises:
        payload["premises"] = body.premises.model_dump(exclude_none=True)
    try:
        return await service.update(conversation_id, request.headers.get(CASE_TOKEN_HEADER), payload, _request_id(request))
    except CaseFileError as exc:
        raise _case_file_error(exc) from exc


@router.post(
    "/case-files/{conversation_id}/documents",
    summary="Cargar un documento del kit de muestra (se lee con IA y se descarta; solo se guarda lo leído)",
)
async def upload_case_document(
    conversation_id: uuid.UUID,
    request: Request,
    slot: str = Form(..., max_length=20),
    file: UploadFile = File(...),
) -> dict[str, Any]:
    service = _case_files_service(request)
    limit = settings.case_file_max_upload_bytes
    data = await file.read(limit + 1)
    await file.close()
    if len(data) > limit:
        raise HTTPException(status_code=413, detail={"code": "FILE_TOO_LARGE", "reason": "El archivo supera los 4 MB."})
    try:
        return await service.upload(conversation_id, request.headers.get(CASE_TOKEN_HEADER), slot, data)
    except CaseFileError as exc:
        raise _case_file_error(exc) from exc


@router.delete("/case-files/{conversation_id}/documents/{slot}", summary="Quitar un documento cargado")
async def delete_case_document(conversation_id: uuid.UUID, slot: str, request: Request) -> dict[str, Any]:
    service = _case_files_service(request)
    try:
        return await service.delete_document(conversation_id, request.headers.get(CASE_TOKEN_HEADER), slot)
    except CaseFileError as exc:
        raise _case_file_error(exc) from exc


@router.post("/case-files/{conversation_id}/submit", summary="Presentación simulada (certificados con marca SIMULACIÓN)")
async def submit_case_file(conversation_id: uuid.UUID, request: Request) -> dict[str, Any]:
    service = _case_files_service(request)
    try:
        return await service.submit(conversation_id, request.headers.get(CASE_TOKEN_HEADER))
    except CaseFileError as exc:
        raise _case_file_error(exc) from exc


@router.delete("/case-files/{conversation_id}", status_code=204, summary="Cerrar el expediente y borrar sus datos")
async def close_case_file(conversation_id: uuid.UUID, request: Request) -> Response:
    service = _case_files_service(request)
    try:
        await service.close(conversation_id, request.headers.get(CASE_TOKEN_HEADER))
    except CaseFileError as exc:
        raise _case_file_error(exc) from exc
    return Response(status_code=204)


@router.get("/map/parcel/{smp}")
async def map_parcel(smp: str, request: Request) -> dict[str, Any]:
    """Devuelve un GeoJSON Feature solo si hay geometría de parcela disponible."""
    try:
        data = await request.app.state.territory_service.resolve({"smp": smp}, include_geometry=True)
    except Exception as exc:
        logger.exception("Map parcel failed request_id=%s", _request_id(request))
        raise HTTPException(status_code=503, detail="map_data_unavailable") from exc
    parcel = data.get("parcel")
    if not parcel:
        raise HTTPException(status_code=404, detail={"code": "parcel_not_found", "smp": smp, "warnings": data.get("warnings", [])})
    sources = await _source_versions_for_territory(request, data)
    geometry = parcel.get("geometry")
    if not geometry:
        return {
            "type": "Feature", "id": parcel.get("id"), "geometry": None,
            "properties": {
                "smp": parcel.get("smp"), "geometry_status": parcel.get("geometry_status", "unavailable"),
                "source_version_id": parcel.get("source_version_id"),
                "geometry_source_version_id": parcel.get("geometry_source_version_id"),
                "warnings": data.get("warnings", []),
            },
            "status": "partial",
            "warnings": data.get("warnings", []),
            "request_id": str(_request_id(request)),
            "sources": sources,
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }
    urban_rule = (data.get("urban_rules") or [None])[0] or {}
    return {
        "type": "Feature", "id": parcel.get("id"), "geometry": geometry,
        "properties": {
            "smp": parcel.get("smp"), "partida_ma": parcel.get("partida_ma"),
            "barrio": parcel.get("barrio"), "comuna": parcel.get("comuna"),
            "mixturas": urban_rule.get("mixturas", []),
            "special_districts": urban_rule.get("special_districts", []),
            "indicators": {key: urban_rule.get(key) for key in ("sm", "catalogado", "rh", "ensanche", "apertura", "lep", "ci_digital", "anac") if urban_rule.get(key) is not None},
            "source_version_id": parcel.get("source_version_id"),
            "geometry_source_version_id": parcel.get("geometry_source_version_id"),
            "resolution_method": parcel.get("match_method"),
        },
        "status": "resolved",
        "warnings": data.get("warnings", []),
        "request_id": str(_request_id(request)),
        "sources": sources,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/context/parcel/{smp}")
async def parcel_context(smp: str, request: Request) -> dict[str, Any]:
    """Contexto territorial consultable sin geocodificar otra vez una dirección."""
    try:
        data = await request.app.state.territory_service.resolve({"smp": smp}, include_geometry=False)
    except Exception as exc:
        logger.exception("Parcel context failed request_id=%s", _request_id(request))
        raise HTTPException(status_code=503, detail="territory_context_unavailable") from exc
    if not data.get("parcel"):
        raise HTTPException(status_code=404, detail={"code": "parcel_not_found", "smp": smp, "warnings": data.get("warnings", [])})
    parcel = data["parcel"]
    urban_rule = (data.get("urban_rules") or [None])[0]
    sources = await _source_versions_for_territory(request, data)
    return {
        "smp": parcel.get("smp"),
        "parcel": {
            **{k: parcel.get(k) for k in ("id", "smp", "partida_ma", "source_version_id", "geometry_source_version_id", "match_method", "match_distance_m")},
            "confirmation_required": parcel.get("match_method") == "postgis_nearest_within_threshold",
        },
        "administrative": {
            "barrio": {"id": parcel.get("barrio_id"), "name": parcel.get("barrio")} if parcel.get("barrio") else None,
            "comuna": {"id": parcel.get("comuna_id"), "name": parcel.get("comuna")} if parcel.get("comuna") else None,
        },
        "urbanism": {
            "status": "available" if urban_rule else "unavailable",
            "mixturas": (urban_rule or {}).get("mixturas", []),
            "special_districts": (urban_rule or {}).get("special_districts", []),
            "indicators": {k: (urban_rule or {}).get(k) for k in ("sm", "catalogado", "rh", "ensanche", "apertura", "lep", "ci_digital", "anac") if (urban_rule or {}).get(k) is not None},
            "source_version_id": (urban_rule or {}).get("source_version_id"),
        },
        "land_use": data.get("land_use", []),
        "resolution_status": data.get("resolution_status", "not_resolved"),
        "status": (
            "resolved"
            if urban_rule and data.get("resolution_status") == "resolved"
            and parcel.get("match_method") != "postgis_nearest_within_threshold"
            else "partial"
        ),
        "warnings": data.get("warnings", []),
        "request_id": str(_request_id(request)),
        "sources": sources,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }



@router.get("/activities")
async def search_activities(
    request: Request,
    search: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    """Catálogo/autocomplete oficial para selección explícita del rubro en el Frontend."""
    if search is not None:
        search = " ".join(search.split()) or None
    result = await request.app.state.activity_repository.search_catalog(search, limit=limit, offset=offset)
    source_ids = {
        int(item["source_version_id"]) for item in result["items"]
        if item.get("source_version_id") is not None
    }
    result["sources"] = await request.app.state.source_repository.get_versions(source_ids) if source_ids else []
    result["status"] = "available" if result["items"] else "empty"
    result["request_id"] = str(_request_id(request))
    result["generated_at"] = datetime.now(timezone.utc).isoformat()
    return result


@router.get("/activities/{activity_id}/procedures")
async def activity_procedures(activity_id: int, request: Request) -> dict[str, Any]:
    if activity_id < 1:
        raise HTTPException(status_code=422, detail="invalid_activity_id")
    flow = request.app.state.territory_flow_service
    try:
        mapping, procedures = await flow._load_procedures(activity_id)
    except Exception as exc:
        logger.exception("Activity procedures failed request_id=%s", _request_id(request))
        raise HTTPException(status_code=503, detail="procedure_data_unavailable") from exc
    source_ids = procedure_source_ids(mapping, procedures)
    sources = await request.app.state.source_repository.get_versions(source_ids) if source_ids else []
    complete = bool(procedures) and all(
        item.get("detail_schema_status", "available") == "available"
        and any(item.get(key) for key in ("requisitos", "documentos", "pasos", "reglas"))
        for item in procedures
    )
    detail_status = "available" if complete else ("partial" if procedures else "not_loaded")
    warnings = list(mapping.get("warnings", []))
    warnings.extend(warning for item in procedures for warning in item.get("detail_warnings", []))
    if not procedures:
        warnings.append("PROCEDURE_DETAILS_NOT_LOADED")
    elif not complete:
        warnings.append("PROCEDURE_CONTENT_INCOMPLETE")
    return {
        "activity_id": activity_id,
        "procedure_type_mapping": mapping,
        "procedure_details_status": detail_status,
        "procedures": procedures,
        "sources": sources,
        "request_id": str(_request_id(request)),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "warnings": list(dict.fromkeys(warnings)),
    }
