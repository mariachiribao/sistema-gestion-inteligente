"""Rutas HTTP v1: validación de entrada y traducción de errores a HTTP."""

import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field, field_validator

from app.api.query_context import QueryResponse
from app.core.config import settings
from app.integrations.ollama import OllamaClientError
from app.integrations.usig import USIGClientError



router = APIRouter(prefix="/api/v1")


class GeocodingRequest(BaseModel):
    address: str = Field(
        min_length=3,
        max_length=250,
    )

    @field_validator("address")
    @classmethod
    def clean_address(cls, value: str) -> str:
        return " ".join(value.split())



class UrbanEvaluationRequest(BaseModel):
    activity: str = Field(min_length=2, max_length=200)
    address: str | None = Field(default=None, max_length=250)
    smp: str | None = Field(default=None, max_length=100)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    surface_m2: float | None = Field(default=None, gt=0)
    street_width_m: float | None = Field(default=None, gt=0)
    frontage_m: float | None = Field(default=None, gt=0)

    @field_validator("activity")
    @classmethod
    def clean_activity(cls, value: str) -> str:
        return " ".join(value.split())

    @field_validator("address", "smp")
    @classmethod
    def clean_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = " ".join(value.split())
        return cleaned or None

class QueryRequest(BaseModel):
    question: str = Field(
        min_length=5,
        max_length=4000,
    )
    activity: str = Field(
        min_length=2,
        max_length=200,
    )
    address: str | None = Field(
        default=None,
        max_length=250,
    )
    surface_m2: float | None = Field(default=None, gt=0)
    street_width_m: float | None = Field(default=None, gt=0)
    frontage_m: float | None = Field(default=None, gt=0)
    retrieve_evidence: bool = False
    generate_answer: bool = False

    @field_validator("question", "activity")
    @classmethod
    def clean_required_text(cls, value: str) -> str:
        return " ".join(value.split())

    @field_validator("address")
    @classmethod
    def clean_address(
        cls,
        value: str | None,
    ) -> str | None:
        if value is None:
            return None

        cleaned = " ".join(value.split())

        return cleaned or None


def _request_id(request: Request) -> uuid.UUID:
    return request.state.request_id


@router.get("/health")
async def health() -> dict[str, str]:
    return {
        "status": "ok",
        "version": settings.app_version,
    }


@router.get("/ready")
async def ready(request: Request) -> dict[str, str]:
    pool = request.app.state.db_pool

    try:
        async with pool.connection() as conn:
            async with conn.cursor() as cur:
                await cur.execute("SELECT 1")
                await cur.fetchone()

        return {"status": "ready"}

    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="database_unavailable",
        ) from exc


@router.post("/geocoding")
async def geocode(
    body: GeocodingRequest,
    request: Request,
) -> dict[str, Any]:
    try:
        service = request.app.state.geocoding_service

        result = await service.geocode(body.address)

        payload = result.to_dict()
        payload["usig_map_url"] = service.map_url(result)

        return payload

    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    except USIGClientError as exc:
        raise HTTPException(
            status_code=502,
            detail="geocoding_failed",
        ) from exc


@router.get("/territory")
async def territory(
    request: Request,
    smp: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
) -> dict[str, Any]:
    if (latitude is None) != (longitude is None):
        raise HTTPException(
            status_code=422,
            detail="latitude_and_longitude_must_be_provided_together",
        )

    try:
        service = request.app.state.territory_service

        return await service.resolve(
            {
                "smp": smp,
                "latitude": latitude,
                "longitude": longitude,
            },
            include_geometry=True,
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

@router.get("/territory/postgis-check")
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



@router.post("/territory/evaluate")
async def evaluate_territory_use(
    body: UrbanEvaluationRequest,
    request: Request,
) -> dict[str, Any]:
    if body.address and body.smp:
        raise HTTPException(status_code=422, detail="address_and_smp_are_mutually_exclusive")
    if (body.latitude is None) != (body.longitude is None):
        raise HTTPException(status_code=422, detail="latitude_and_longitude_must_be_provided_together")

    service = request.app.state.urban_evaluation_service

    if body.address:
        location = await request.app.state.geocoding_service.geocode(body.address)
        territory = await request.app.state.territory_service.resolve(location)
    else:
        territory = await request.app.state.territory_service.resolve(
            {"smp": body.smp, "latitude": body.latitude, "longitude": body.longitude}
        )

    try:
        result = await service.evaluate(
            body.activity,
            territory.get("urban_rules", [None])[0] if territory.get("urban_rules") else None,
            surface_m2=body.surface_m2,
            street_width_m=body.street_width_m,
            frontage_m=body.frontage_m,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    result["territory"] = territory
    return result

@router.post(
    "/queries",
    response_model=QueryResponse,
)
async def query(
    body: QueryRequest,
    request: Request,
) -> dict[str, Any]:
    if len(body.question) > settings.max_request_chars:
        raise HTTPException(
            status_code=413,
            detail="request_too_large",
        )

    try:
        return await request.app.state.query_service.execute(
            body.question,
            body.activity,
            body.address,
            body.retrieve_evidence,
            body.generate_answer,
            _request_id(request),
            body.surface_m2,
            body.street_width_m,
            body.frontage_m,
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    except RuntimeError as exc:
        if str(exc) == "query_capacity_exhausted":
            raise HTTPException(
                status_code=429,
                detail="query_capacity_exhausted",
            ) from exc

        if str(exc) == "query_unavailable":
            raise HTTPException(
                status_code=503,
                detail="query_unavailable",
            ) from exc

        raise

    except USIGClientError as exc:
        raise HTTPException(
            status_code=502,
            detail="geocoding_failed",
        ) from exc

    except OllamaClientError as exc:
        raise HTTPException(
            status_code=502,
            detail="ai_service_unavailable",
        ) from exc