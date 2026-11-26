"""Expediente simulado del trámite exprés (TAD N° 2228, rubro 1.5.3).

El expediente ES el caso: cuelga de la conversación del chat (`conversations`), comparte sus datos
(slots) y su caso vigente (`current_case_run_id`). El panel, el chat y la simulación leen y escriben
el mismo modelo.

- Acceso con un token propio (`X-SGI-Case-Token`): se entrega una vez al crearlo y se guarda su
  sha256. Sin login real (MVP); el conversation_id solo no alcanza para ver datos del titular.
- Vence a las 72 h de la última actividad (purga perezosa; Render Free no tiene cron).
- Los archivos no se guardan: solo lo que la IA leyó (por hash) y lo que la persona confirmó.
- Las reglas deterministas deciden (`case_rules.py`); la IA solo lee y explica.
- Nunca se presenta como trámite real: aviso, marca "SIMULACIÓN — sin validez oficial" y derivación a TAD.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
import uuid
from datetime import datetime, timezone
from typing import Any

from app.core.config import Settings
from app.repositories.conversations import ConversationRepository
from app.services import sample_kit
from app.services.case_flow import DEFAULT_FLOW_ID, DEFAULT_FLOW_VERSION, Flow, load_flow, parse_flow_key
from app.services.case_rules import RuleContext, evaluate
from app.services.chat_state import empty_slots
from app.services.document_extraction import DocumentExtractionService, ExtractionError
from app.services.initial_query import extract_address
from app.services.procedure_eligibility import PREMISES_FIELDS, normalize_premises

logger = logging.getLogger(__name__)

TOKEN_HEADER = "X-SGI-Case-Token"
HOLDER_FIELDS = ("kind", "nombre", "apellido", "dni", "cuit")
CORRECTABLE_FIELDS = {
    "dni": ("nombre", "apellido", "numero"),
    "constancia": ("cuit", "nombre"),
    "contrato": ("locatario", "domicilio", "superficie_m2", "fecha_inicio", "fecha_fin", "menciona_entrepiso"),
    "reglamento": ("prohibe_actividad",),
}


class CaseFileError(Exception):
    def __init__(self, status: int, code: str, reason: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(reason)
        self.status = status
        self.code = code
        self.reason = reason
        self.details = details


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _empty_case_file() -> dict[str, Any]:
    return {"holder": {"kind": "humana"}, "documents": {}, "declarations": {}, "stage_acks": {}, "submission": None}


class CaseFileService:
    def __init__(
        self,
        settings: Settings,
        *,
        chat: Any,
        extraction: DocumentExtractionService,
        extractions_repo: Any,
        geocoding: Any,
        conversations: ConversationRepository | None = None,
        today: Any = None,
    ) -> None:
        self.settings = settings
        self.chat = chat
        self.extraction = extraction
        self.extractions_repo = extractions_repo
        self.geocoding = geocoding
        self.conversations = conversations or ConversationRepository()
        self._today = today or (lambda: datetime.now(timezone.utc).date())

    # ------------------------------------------------------------------ acceso
    async def create(self, conversation_id: uuid.UUID) -> dict[str, Any]:
        try:
            purged = await self.conversations.purge_expired_case_files(limit=50)
            if purged:
                logger.info("case_files_purged count=%d", purged)
        except Exception:  # noqa: BLE001 - la purga no debe impedir crear un expediente
            logger.warning("case_files_purge_failed")
        conv = await self.conversations.get_case_file(conversation_id)
        if conv is None:
            raise CaseFileError(404, "CONVERSATION_NOT_FOUND", "La conversación no existe.")
        if conv.get("case_file") and not conv.get("expired"):
            raise CaseFileError(409, "CASE_FILE_EXISTS", "Esta consulta ya tiene un expediente. Usá su token o cerralo.")
        case = await self._case(conv)
        if not case or not (case.get("location") or {}).get("smp") or not (case.get("activity") or {}).get("code"):
            raise CaseFileError(409, "CASE_NOT_READY", "Primero completá la consulta: rubro y dirección del local.")
        flow = load_flow(DEFAULT_FLOW_ID, DEFAULT_FLOW_VERSION)
        token = secrets.token_urlsafe(32)
        case_file = _empty_case_file()
        view = await self._view(conv | {"case_file": case_file, "flow_version": flow.key}, case=case)
        case_file["summary"] = view["summary"]
        await self.conversations.save_case_file(
            conversation_id, case_file=case_file, ttl_hours=self.settings.case_file_ttl_hours,
            token_hash=_hash_token(token), flow_version=flow.key,
        )
        return {"token": token, "token_header": TOKEN_HEADER, **view}

    async def _authorized(self, conversation_id: uuid.UUID, token: str | None) -> dict[str, Any]:
        conv = await self.conversations.get_case_file(conversation_id)
        if conv is None or not conv.get("case_file") or not conv.get("case_token_hash"):
            raise CaseFileError(404, "CASE_FILE_NOT_FOUND", "No hay un expediente para esta consulta.")
        if not token or not hmac.compare_digest(_hash_token(token), conv["case_token_hash"]):
            raise CaseFileError(403, "CASE_FILE_FORBIDDEN", "El token del expediente no es válido.")
        if conv.get("expired"):
            await self.conversations.clear_case_file(conversation_id)
            raise CaseFileError(410, "CASE_FILE_EXPIRED", "El expediente venció (72 h sin actividad) y se borró. Podés iniciar otro.")
        return conv

    async def get(self, conversation_id: uuid.UUID, token: str | None) -> dict[str, Any]:
        conv = await self._authorized(conversation_id, token)
        return await self._view(conv)

    async def close(self, conversation_id: uuid.UUID, token: str | None) -> None:
        await self._authorized(conversation_id, token)
        await self.conversations.clear_case_file(conversation_id)

    # ------------------------------------------------------------------ cambios
    async def update(self, conversation_id: uuid.UUID, token: str | None, body: dict[str, Any], request_id: uuid.UUID) -> dict[str, Any]:
        conv = await self._authorized(conversation_id, token)
        case_file = conv["case_file"]
        if case_file.get("submission"):
            # Después de presentar solo se marca el checklist (etapa C).
            body = {"stage_acks": body.get("stage_acks")} if body.get("stage_acks") else {}

        holder = body.get("holder")
        if holder:
            current = case_file.setdefault("holder", {})
            for key in HOLDER_FIELDS:
                if key in holder and holder[key] is not None:
                    value = str(holder[key]).strip()
                    current[key] = "".join(ch for ch in value if ch.isdigit()) if key in ("dni", "cuit") else value

        case_updates: dict[str, Any] = {}
        if body.get("premises"):
            case_updates.update(normalize_premises(body["premises"]))
        if body.get("surface_m2") is not None:
            case_updates["surface_m2"] = float(body["surface_m2"])
        if case_updates:
            await self.chat.apply_form_update(conversation_id, case_updates, request_id)

        flow = self._flow(conv)
        valid_declarations = {d.code for d in flow.declarations}
        for code, accepted in (body.get("declarations") or {}).items():
            if code in valid_declarations:
                if accepted:
                    case_file.setdefault("declarations", {})[code] = datetime.now(timezone.utc).isoformat()
                else:
                    case_file.setdefault("declarations", {}).pop(code, None)
        checklist = {s.id for s in flow.steps if s.mode == "checklist"}
        for step_id, done in (body.get("stage_acks") or {}).items():
            if step_id in checklist:
                if done:
                    case_file.setdefault("stage_acks", {})[step_id] = datetime.now(timezone.utc).isoformat()
                else:
                    case_file.setdefault("stage_acks", {}).pop(step_id, None)

        for slot, change in (body.get("documents") or {}).items():
            meta = (case_file.get("documents") or {}).get(slot)
            if not meta:
                continue
            corrections = meta.setdefault("corrections", {})
            for name, value in (change.get("corrections") or {}).items():
                if name in CORRECTABLE_FIELDS.get(slot, ()):
                    corrections[name] = value
            if change.get("confirm"):
                meta["confirmed_at"] = datetime.now(timezone.utc).isoformat()
            if slot == "contrato" and "domicilio" in (change.get("corrections") or {}):
                meta["address_check"] = await self._check_address(corrections["domicilio"])

        return await self._save_and_view(conversation_id, conv, case_file)

    async def upload(self, conversation_id: uuid.UUID, token: str | None, slot: str, data: bytes) -> dict[str, Any]:
        conv = await self._authorized(conversation_id, token)
        case_file = conv["case_file"]
        if case_file.get("submission"):
            raise CaseFileError(409, "CASE_FILE_SUBMITTED", "El expediente ya se presentó (simulación).")
        flow = self._flow(conv)
        if slot not in flow.documents:
            raise CaseFileError(422, "UNKNOWN_DOCUMENT_SLOT", "Ese documento no forma parte del trámite.")
        try:
            extraction = await self.extraction.extract(slot, data)
        except ExtractionError as exc:
            status = 503 if exc.code in ("AI_UNAVAILABLE", "AI_DAILY_LIMIT") else 413 if exc.code == "FILE_TOO_LARGE" else 422
            raise CaseFileError(status, exc.code, exc.reason) from exc
        meta = {
            "extraction_id": str(extraction["id"]), "sha256": extraction["sha256"],
            "kit_item_id": extraction["kit_item_id"], "uploaded_at": datetime.now(timezone.utc).isoformat(),
            "cached": bool(extraction.get("cached")), "corrections": {}, "confirmed_at": None,
        }
        if slot == "contrato":
            meta["address_check"] = await self._check_address((extraction.get("fields") or {}).get("domicilio"))
        case_file.setdefault("documents", {})[slot] = meta
        return await self._save_and_view(conversation_id, conv, case_file)

    async def delete_document(self, conversation_id: uuid.UUID, token: str | None, slot: str) -> dict[str, Any]:
        conv = await self._authorized(conversation_id, token)
        case_file = conv["case_file"]
        if case_file.get("submission"):
            raise CaseFileError(409, "CASE_FILE_SUBMITTED", "El expediente ya se presentó (simulación).")
        (case_file.get("documents") or {}).pop(slot, None)
        return await self._save_and_view(conversation_id, conv, case_file)

    async def submit(self, conversation_id: uuid.UUID, token: str | None) -> dict[str, Any]:
        conv = await self._authorized(conversation_id, token)
        case_file = conv["case_file"]
        if case_file.get("submission"):
            return await self._view(conv)
        view = await self._view(conv)
        review = view["review"]
        if not review["ready_to_submit"]:
            raise CaseFileError(409, "CASE_FILE_NOT_READY", "Todavía hay observaciones que impiden presentar.",
                                {"blocking": review["blocking"], "missing": review["missing"],
                                 "unconfirmed_documents": review["unconfirmed_documents"]})
        number = f"SIM-2228-{uuid.uuid4().hex[:8].upper()}"
        now = datetime.now(timezone.utc).isoformat()
        notice = "SIMULACIÓN — sin validez oficial"
        case_file["submission"] = {
            "number": number,
            "submitted_at": now,
            "notice": notice,
            "verdicts": [{"rule_id": o["rule_id"], "level": o["level"]} for o in review["observations"]],
            "certificates": {
                "caa": {"title": "Certificado de Aptitud Ambiental (simulado)", "number": f"{number}-CAA", "notice": notice},
                "autorizacion": {"title": "Certificado de Autorización (simulado)", "number": f"{number}-AUT", "notice": notice},
                # El QR codifica solo este texto: nunca un sitio oficial.
                "oblea_qr_payload": f"{notice}. Ensayo TADiA {number}. No es una oblea real.",
            },
        }
        return await self._save_and_view(conversation_id, conv, case_file)

    # ------------------------------------------------------------------ internos
    async def _save_and_view(self, conversation_id: uuid.UUID, conv: dict[str, Any], case_file: dict[str, Any]) -> dict[str, Any]:
        fresh = await self.conversations.get_case_file(conversation_id) or conv  # slots/caso tras el formulario
        view = await self._view(fresh | {"case_file": case_file})
        case_file["summary"] = view["summary"]
        await self.conversations.save_case_file(conversation_id, case_file=case_file, ttl_hours=self.settings.case_file_ttl_hours)
        return view

    def _flow(self, conv: dict[str, Any]) -> Flow:
        flow_id, version = parse_flow_key(conv.get("flow_version") or f"{DEFAULT_FLOW_ID}@{DEFAULT_FLOW_VERSION}")
        return load_flow(flow_id, version)

    async def _case(self, conv: dict[str, Any]) -> dict[str, Any] | None:
        run_id = conv.get("current_case_run_id")
        return await self.conversations.get_case(run_id) if run_id else None

    async def _check_address(self, domicilio: Any) -> dict[str, Any]:
        """Normaliza la dirección del documento con USIG y devuelve su SMP (se compara por parcela)."""
        text = str(domicilio or "").strip()
        address = extract_address(text) or extract_address(f"en {text}") or text
        if not address:
            return {"status": "not_found"}
        try:
            result = await self.geocoding.geocode(address)
        except Exception as exc:  # noqa: BLE001 - dirección no encontrada o USIG caído: queda "a revisar"
            logger.info("case_file_address_check_failed (%s)", type(exc).__name__)
            return {"status": "not_found"}
        smp = getattr(result, "smp", None)
        if not smp:
            return {"status": "not_found"}
        return {"status": "different", "smp": smp, "normalized": getattr(result, "normalized_address", None)}

    async def _view(self, conv: dict[str, Any], *, case: dict[str, Any] | None = None) -> dict[str, Any]:
        flow = self._flow(conv)
        case = case if case is not None else (await self._case(conv) or {})
        slots = {**empty_slots(), **(conv.get("slots") or {})}
        case_file = conv.get("case_file") or _empty_case_file()
        metas = case_file.get("documents") or {}
        extractions = await self.extractions_repo.get_many([uuid.UUID(m["extraction_id"]) for m in metas.values()])

        documents: dict[str, dict[str, Any]] = {}
        documents_view: dict[str, Any] = {}
        case_smp = (case.get("location") or {}).get("smp")
        for slot, meta in metas.items():
            row = extractions.get(meta["extraction_id"]) or {}
            leido = dict(row.get("fields") or {})
            efectivos = {**leido, **(meta.get("corrections") or {})}
            documents[slot] = efectivos
            check = meta.get("address_check")
            if check and check.get("smp"):
                check = {**check, "status": "same" if check["smp"] == case_smp else "different"}
                meta["address_check"] = check
            documents_view[slot] = {
                "title": flow.documents[slot].title if slot in flow.documents else slot,
                "kit_item_id": meta.get("kit_item_id"),
                "read_by_ai": {k: v for k, v in leido.items() if k not in ("legible", "campos_ilegibles", "tiene_marca_muestra")},
                "legible": leido.get("legible"),
                "unreadable_fields": leido.get("campos_ilegibles") or [],
                "corrections": meta.get("corrections") or {},
                "confirmed": bool(meta.get("confirmed_at")),
                "address_check": check,
                "model": row.get("model"),
                "cached": meta.get("cached"),
            }

        ctx = RuleContext(flow=flow, case=case, slots=slots, case_file=case_file, documents=documents, today=self._today())
        review = evaluate(ctx)
        state = self._state(flow, case_file, review)
        current = next(
            (s for s in flow.steps if review["steps"][s.id]["status"] in ("pending", "block", "to_confirm")
             and s.mode in ("simulated", "system")),
            None,
        )
        # Para el chat: etapas, estados y códigos de observación, nunca valores ni contenido de documentos.
        summary = {
            "flujo": flow.key,
            "estado": state,
            "paso_actual": current.id if current else None,
            "paso_actual_titulo": current.title if current else None,
            "pasos": {sid: s["status"] for sid, s in review["steps"].items()},
            "observaciones": [
                {"regla": o["rule_id"], "nivel": o["level"], "fuente": f"{o['source']['code']} {o['source']['ref']}"}
                for o in review["observations"] if o["level"] != "ok"
            ],
        }
        derivation = None
        if review["derived"]:
            code = "PERSONA_JURIDICA" if (case_file.get("holder") or {}).get("kind") == "juridica" else "CON_PLANO"
            derivation = next((d.model_dump() for d in flow.derivations if d.code == code), None)

        return {
            "conversation_id": str(conv["id"]),
            "flow": flow.model_dump(exclude={"rules"}),
            "state": state,
            "notices": {
                "simulation": flow.simulation_notice,
                "documents": flow.documents_notice,
                "verification": flow.verification_notice,
            },
            "cost": flow.cost.model_dump(),
            "holder": case_file.get("holder") or {},
            "case_fields": {k: slots.get(k) for k in ("address", "activity_code", "surface_m2", *PREMISES_FIELDS)},
            "case": {
                "activity": case.get("activity"), "location": case.get("location"),
                "compatibility": {k: (case.get("compatibility") or {}).get(k) for k in ("status", "selected_mixtura")},
                "procedure_type_mapping": case.get("procedure_type_mapping"),
                "case_requirements": case.get("case_requirements"),
            },
            "documents": documents_view,
            "declarations": {
                d.code: {"text": d.text, "source": d.source.model_dump(),
                         "required": not d.required_when or slots.get(d.required_when) is True,
                         "accepted_at": (case_file.get("declarations") or {}).get(d.code)}
                for d in flow.declarations
            },
            "stage_acks": case_file.get("stage_acks") or {},
            "review": review,
            "summary": summary,
            "derivation": derivation,
            "submission": case_file.get("submission"),
            "kit": {"items": sample_kit.public_items(), "persona": sample_kit.persona(),
                    "kit_only": self.settings.case_files_kit_only},
            "expires_in_hours": self.settings.case_file_ttl_hours,
        }

    @staticmethod
    def _state(flow: Flow, case_file: dict[str, Any], review: dict[str, Any]) -> str:
        if review["derived"]:
            return "derived"
        if case_file.get("submission"):
            checklist = [s.id for s in flow.steps if s.mode == "checklist"]
            done = case_file.get("stage_acks") or {}
            return "completed" if all(done.get(s) for s in checklist) else "C_in_progress"
        steps = review["steps"]
        a_pending = any(steps[s.id]["status"] in ("pending", "block", "to_confirm") for s in flow.steps if s.stage == "A")
        if a_pending:
            return "A_in_progress"
        if review["ready_to_submit"]:
            return "ready_to_submit"
        return "B_in_progress"

