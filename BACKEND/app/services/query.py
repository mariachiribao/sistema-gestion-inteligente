"""Caso de uso principal: actividad + ubicación + territorio + trámites + evidencia + IA."""

from __future__ import annotations

import asyncio
import logging
import uuid

from app.api.query_context import (
    Actividad,
    Consulta,
    Procedimiento,
    QueryContext,
    QueryResponse,
    Territorio,
    Ubicacion,
)
from app.core.config import settings
from app.integrations.ollama import OllamaClient, OllamaClientError
from app.integrations.usig import USIGClientError
from app.rag.service import RagService
from app.repositories.activity import ActivityRepository
from app.repositories.ai_model import AIModelRepository
from app.repositories.queries import QueryRepository
from app.repositories.sources import SourceRepository
from app.services.geocoding import GeocodingService
from app.services.procedures import ProcedureService
from app.services.territory import TerritoryService

logger = logging.getLogger(__name__)


class QueryService:
    """Servicio reutilizable por proceso; recibe servicios compartidos desde el composition root."""

    def __init__(
        self,
        ollama: OllamaClient,
        geocoding_service: GeocodingService,
        territory_service: TerritoryService,
    ) -> None:
        self.activity = ActivityRepository()
        self.geo = geocoding_service
        self.territory = territory_service
        self.procedure = ProcedureService()
        self.rag = RagService(ollama)
        self.queries = QueryRepository()
        self.models = AIModelRepository()
        self.sources = SourceRepository()
        self._query_slots = asyncio.Semaphore(settings.query_max_concurrency)

    async def execute(
        self,
        question: str,
        activity_input: str,
        address: str | None,
        retrieve_evidence: bool,
        generate_answer: bool,
        request_id: uuid.UUID,
    ) -> dict:
        try:
            await asyncio.wait_for(
                self._query_slots.acquire(),
                timeout=settings.query_queue_timeout_seconds,
            )
        except TimeoutError as exc:
            raise RuntimeError("query_capacity_exhausted") from exc

        try:
            return await self._execute_inner(
                question,
                activity_input,
                address,
                retrieve_evidence,
                generate_answer,
                request_id,
            )
        finally:
            self._query_slots.release()

    async def _execute_inner(
        self,
        question: str,
        activity_input: str,
        address: str | None,
        retrieve_evidence: bool,
        generate_answer: bool,
        request_id: uuid.UUID,
    ) -> dict:
        tasks = {
            "activity": asyncio.create_task(self.activity.resolve(activity_input)),
        }
        if generate_answer:
            tasks["chat_model"] = asyncio.create_task(
                self.models.id_for("ollama", settings.ollama_chat_model, "chat")
            )
        if retrieve_evidence and settings.rag_enabled:
            tasks["embedding_model"] = asyncio.create_task(
                self.models.id_for("ollama", settings.ollama_embed_model, "embedding")
            )

        try:
            results = await asyncio.gather(*tasks.values())
        except asyncio.CancelledError:
            for task in tasks.values():
                if not task.done():
                    task.cancel()
            await asyncio.gather(*tasks.values(), return_exceptions=True)
            raise
        except Exception as exc:
            for task in tasks.values():
                if not task.done():
                    task.cancel()
            await asyncio.gather(*tasks.values(), return_exceptions=True)
            logger.exception(
                "Falló la preparación de la query request_id=%s",
                request_id,
            )
            raise RuntimeError("query_unavailable") from exc

        result_map = dict(zip(tasks, results, strict=True))
        activity = result_map["activity"]
        chat_model_id = result_map.get("chat_model")
        embedding_model_id = result_map.get("embedding_model")
        query_id = await self.queries.start(
            request_id,
            question,
            activity_input,
            address,
            chat_model_id,
            embedding_model_id,
        )

        try:
            if activity is None:
                raise ValueError("Actividad no encontrada en el catálogo.")

            if address:
                location, procedures = await asyncio.gather(
                    self.geo.geocode(address),
                    self.procedure.resolve(activity["id"]),
                )
            else:
                location = None
                procedures = await self.procedure.resolve(activity["id"])

            territory = await self.territory.resolve(location, include_geometry=False)

            await self.queries.update_context(
                query_id,
                activity["name"],
                location.normalized_address if location else None,
                location.street_code if location else None,
                location.latitude if location else None,
                location.longitude if location else None,
                territory.get("smp"),
            )

            evidence = (
                await self.rag.retrieve(
                    question,
                    embedding_model_id,
                    activity["code"],
                )
                if retrieve_evidence and settings.rag_enabled
                else []
            )

            context = self._build_context(
                question,
                activity_input,
                address,
                activity,
                location,
                territory,
                procedures,
            )

            source_ids = self._collect_source_version_ids(context, evidence)
            sources = await self.sources.get_versions(source_ids)
            context = context.model_copy(update={"fuentes": sources})

            answer = (
                await self.rag.generate(
                    question,
                    context.model_dump(mode="json"),
                    evidence,
                )
                if generate_answer
                else None
            )

            await self.queries.add_evidence(query_id, evidence)
            await self.queries.add_source_evidence(query_id, source_ids)

            partial = bool((location and location.warnings) or not procedures)
            await self.queries.complete(query_id, answer, partial=partial)

            response = QueryResponse(
                query_id=str(query_id),
                status="partial" if partial else "completed",
                answer=answer,
                context=context,
                evidence=evidence,
                links={"usig_map": self.geo.map_url(location)},
            )
            return response.model_dump(mode="json")
        except ValueError as exc:
            await self._safe_fail(query_id, "validation_error", str(exc))
            raise
        except OllamaClientError:
            await self._safe_fail(query_id, "ollama_unavailable")
            raise
        except USIGClientError:
            await self._safe_fail(query_id, "usig_unavailable")
            raise
        except asyncio.CancelledError:
            await self._safe_fail(query_id, "request_cancelled")
            raise
        except Exception as exc:
            logger.exception(
                "Query falló query_id=%s request_id=%s",
                query_id,
                request_id,
            )
            await self._safe_fail(query_id, "query_failed")
            raise RuntimeError("query_unavailable") from exc

    @staticmethod
    def _build_context(
        question: str,
        activity_input: str,
        address: str | None,
        activity: dict,
        location,
        territory: dict,
        procedures: list[dict],
    ) -> QueryContext:
        return QueryContext(
            consulta=Consulta(
                texto_original=question,
                actividad_original=activity_input,
                direccion_original=address,
            ),
            actividad=Actividad(
                id=activity["id"],
                codigo=activity["code"],
                nombre=activity["name"],
                categoria=activity.get("category"),
                estado_mapeo=activity.get("mapping_status"),
                source_version_id=activity.get("source_version_id"),
                alias_source_version_id=activity.get("alias_source_version_id"),
            ),
            ubicacion=(
                Ubicacion(
                    direccion_original=location.input_address,
                    direccion_normalizada=location.normalized_address,
                    latitud=location.latitude,
                    longitud=location.longitude,
                    smp=location.smp,
                    codigo_calle=location.street_code,
                    altura=location.height,
                    advertencias=location.warnings,
                    desde_cache=location.from_cache,
                    source_version_id=location.source_version_id,
                )
                if location
                else None
            ),
            territorio=Territorio(
                parcela=territory.get("parcel"),
                reglas_urbanisticas=territory.get("urban_rules", []),
                usos_suelo=territory.get("land_use", []),
            ),
            procedimientos=[Procedimiento(**item) for item in procedures],
        )

    @staticmethod
    def _collect_source_version_ids(
        context: QueryContext,
        evidence: list[dict],
    ) -> set[int]:
        ids: set[int] = set()
        if context.ubicacion and context.ubicacion.source_version_id is not None:
            ids.add(context.ubicacion.source_version_id)
        if context.actividad.source_version_id is not None:
            ids.add(context.actividad.source_version_id)
        if context.actividad.alias_source_version_id is not None:
            ids.add(context.actividad.alias_source_version_id)
        for item in context.territorio.reglas_urbanisticas + context.territorio.usos_suelo:
            value = item.get("source_version_id")
            if value is not None:
                ids.add(int(value))
        if context.territorio.parcela:
            value = context.territorio.parcela.get("source_version_id")
            if value is not None:
                ids.add(int(value))
        for procedure in context.procedimientos:
            if procedure.source_version_id is not None:
                ids.add(procedure.source_version_id)
            for collection in (
                procedure.requisitos,
                procedure.documentos,
                procedure.pasos,
                procedure.reglas,
            ):
                for item in collection:
                    value = item.get("source_version_id")
                    if value is not None:
                        ids.add(int(value))
        for item in evidence:
            value = item.get("source_version_id")
            if value is not None:
                ids.add(int(value))
        return ids

    async def _safe_fail(
        self,
        query_id: uuid.UUID,
        error_code: str,
        message: str | None = None,
    ) -> None:
        try:
            await self.queries.fail(query_id, error_code, message)
        except Exception:
            logger.exception("No se pudo registrar el fallo de query_id=%s", query_id)
