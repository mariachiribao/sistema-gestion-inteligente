"""Expediente simulado de punta a punta con dobles en memoria (sin base ni Gemini real).

Recorrido: caso listo (Corrientes 2500, 1.5.3, 40 m²) → crear expediente (token) → titular →
documentos del kit (la IA falsa devuelve lo que diría del PDF) → errores a propósito → corregir →
declaraciones → presentar (certificados con marca de simulación) → checklist → cerrar.
"""

from __future__ import annotations

import asyncio
import copy
import hashlib
import json
import uuid
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from app.core.config import Settings
from app.services.case_file import CaseFileError, CaseFileService
from app.services.document_extraction import SCHEMAS, DocumentExtractionService
from app.services.llm_budget import LLMBudget
from app.services.procedure_eligibility import annotate_procedures
from app.services.sample_kit import KIT_DIR

ROOT = Path(__file__).resolve().parents[1]
CASE = json.loads((ROOT / "docs/api/ejemplo-chat-3-caso-resuelto.json").read_text(encoding="utf-8"))["case"]
MANIFEST = json.loads((KIT_DIR / "manifest.json").read_text(encoding="utf-8"))
PERSONA = MANIFEST["persona"]
SMP = CASE["location"]["smp"]
PREMISES_OK = {"has_mezzanine": False, "location_type": "ninguna", "accessibility_compliant": True,
               "sells_excluded_products": False, "requires_specific_regime": False}


def kit_bytes(item_id: str) -> bytes:
    return (KIT_DIR / f"{item_id}.pdf").read_bytes()


def ai_reading(item: dict[str, Any]) -> dict[str, Any]:
    exp = item["expected_fields"]
    base = {"legible": True, "campos_ilegibles": [], "tiene_marca_muestra": True}
    if item["slot"] == "dni":
        return {**base, **exp}
    if item["slot"] == "constancia":
        return {**base, **exp, "actividades": ["Venta de café, bebidas y alimentos para llevar"], "fecha_emision": "2026-11-01"}
    if item["slot"] == "contrato":
        return {**base, "locador": "INMOBILIARIA FICTICIA S.A.", "locatario": f"{PERSONA['apellido']} {PERSONA['nombre']}".upper(),
                "domicilio": exp["domicilio"], "superficie_m2": exp["superficie_m2"], "fecha_inicio": "2026-10-01",
                "fecha_fin": exp["fin"], "menciona_entrepiso": exp["menciona_entrepiso"], "destino": "comercio"}
    return {**base, "prohibe_actividad": exp["prohibe_actividad"], "cita": "Artículo 5"}


class FakeLLM:
    """Lee el PDF del kit: responde según el hash del archivo recibido."""

    provider_name = "fake"

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    async def generate_json(self, *, system, user, schema, model=None, timeout_seconds=None, max_retries=None, attachments=None):
        self.calls.append({"model": model, "schema": schema, "attachments": attachments})
        sha = hashlib.sha256(attachments[0].data).hexdigest()
        item = next(i for i in MANIFEST["items"] if i["sha256"] == sha)
        return schema.model_validate(ai_reading(item))


class MemoryConversations:
    def __init__(self) -> None:
        self.rows: dict[uuid.UUID, dict[str, Any]] = {}
        self.cases: dict[uuid.UUID, dict[str, Any]] = {}
        self.expired: set[uuid.UUID] = set()

    def add(self, slots: dict[str, Any], case: dict[str, Any]) -> uuid.UUID:
        cid, run = uuid.uuid4(), uuid.uuid4()
        self.cases[run] = case
        self.rows[cid] = {"id": cid, "slots": slots, "pending": {}, "current_case_run_id": run,
                          "case_file": None, "case_token_hash": None, "flow_version": None, "expires_at": None}
        return cid

    async def get_case_file(self, cid):
        row = self.rows.get(cid)
        return copy.deepcopy({**row, "expired": cid in self.expired}) if row else None

    async def get_case(self, run):
        return copy.deepcopy(self.cases.get(run))

    async def save_case_file(self, cid, *, case_file, ttl_hours, token_hash=None, flow_version=None):
        row = self.rows[cid]
        row["case_file"] = copy.deepcopy(case_file)
        row["case_token_hash"] = token_hash or row["case_token_hash"]
        row["flow_version"] = flow_version or row["flow_version"]
        row["expires_at"] = "later"

    async def clear_case_file(self, cid):
        self.rows[cid].update(case_file=None, case_token_hash=None, flow_version=None, expires_at=None)

    async def purge_expired_case_files(self, limit=50):
        return 0

    async def count_calls_today_by_model(self, models):
        return {m: 0 for m in models}


class MemoryExtractions:
    def __init__(self) -> None:
        self.rows: dict[str, dict[str, Any]] = {}

    async def get_by_hash(self, sha256, schema_version):
        return next((copy.deepcopy(r) for r in self.rows.values() if r["sha256"] == sha256), None)

    async def get_many(self, ids):
        return {str(i): copy.deepcopy(self.rows[str(i)]) for i in ids if str(i) in self.rows}

    async def insert(self, *, sha256, schema_version, kit_item_id, doc_type, model, fields, latency_ms):
        rid = uuid.uuid4()
        self.rows[str(rid)] = {"id": rid, "sha256": sha256, "schema_version": schema_version, "kit_item_id": kit_item_id,
                               "doc_type": doc_type, "model": model, "fields": fields, "latency_ms": latency_ms}
        return copy.deepcopy(self.rows[str(rid)])


class FakeGeocoding:
    async def geocode(self, address: str):
        smp = SMP if "2500" in address else "009-028-099"
        return SimpleNamespace(smp=smp, normalized_address=address.upper())


class FakeChat:
    """Como ChatService.apply_form_update: escribe los slots y reevalúa la elegibilidad."""

    def __init__(self, conversations: MemoryConversations) -> None:
        self.conversations = conversations
        self.updates: list[dict[str, Any]] = []

    async def apply_form_update(self, cid, updates, request_id):
        self.updates.append(updates)
        row = self.conversations.rows[cid]
        row["slots"] = {**row["slots"], **updates}
        case = copy.deepcopy(CASE)
        premises = {k: v for k, v in row["slots"].items() if k in PREMISES_OK or k == "is_ph"}
        annotate_procedures(case["procedures"]["items"], surface_m2=row["slots"].get("surface_m2"),
                            urban_rule={"catalogado": 0, "special_districts": []}, premises=premises,
                            compatibility=case["compatibility"])
        run = uuid.uuid4()
        self.conversations.cases[run] = case
        row["current_case_run_id"] = run
        return {"changes": [], "case": case}


@pytest.fixture
def env():
    settings = Settings(_env_file=None, assistant_daily_llm_limit=200)
    conversations, extractions, llm = MemoryConversations(), MemoryExtractions(), FakeLLM()
    chat = FakeChat(conversations)
    service = CaseFileService(
        settings, chat=chat,
        extraction=DocumentExtractionService(settings, llm, repository=extractions,
                                             budget=LLMBudget(settings, conversations=conversations)),
        extractions_repo=extractions, geocoding=FakeGeocoding(), conversations=conversations,
        today=lambda: date(2026, 11, 25),
    )
    case = copy.deepcopy(CASE)
    annotate_procedures(case["procedures"]["items"], surface_m2=40, urban_rule={"catalogado": 0, "special_districts": []},
                        compatibility=case["compatibility"])
    cid = conversations.add({"address": "Corrientes 2500", "activity_code": "1.5.3", "surface_m2": 40}, case)
    return SimpleNamespace(service=service, conversations=conversations, llm=llm, chat=chat, cid=cid, extractions=extractions)


def run(coro):
    return asyncio.run(coro)


def levels(view):
    return {o["rule_id"]: o["level"] for o in view["review"]["observations"]}


def test_happy_path_from_case_to_simulated_certificates(env):
    created = run(env.service.create(env.cid))
    token = created["token"]
    assert created["state"] == "A_in_progress" and created["token_header"] == "X-SGI-Case-Token"
    assert "SIMULACIÓN" in created["notices"]["simulation"] and created["cost"]["label"] == "Gratuito"
    stored = env.conversations.rows[env.cid]
    assert stored["case_token_hash"] != token and token not in json.dumps(stored["case_file"], default=str)

    s = env.service
    run(s.update(env.cid, token, {"holder": {"kind": "humana", "nombre": PERSONA["nombre"], "apellido": PERSONA["apellido"],
                                             "dni": PERSONA["dni"], "cuit": PERSONA["cuit"]},
                                  "premises": PREMISES_OK}, uuid.uuid4()))
    assert env.chat.updates[-1] == PREMISES_OK  # los datos del local van al mismo caso que el chat
    for item_id, slot in (("dni_ok", "dni"), ("constancia_ok", "constancia"), ("contrato_ok", "contrato")):
        view = run(s.upload(env.cid, token, slot, kit_bytes(item_id)))
        assert view["documents"][slot]["read_by_ai"] and not view["documents"][slot]["confirmed"]
    assert view["documents"]["contrato"]["address_check"]["status"] == "same"
    # Sin confirmar lo que leyó la IA no se puede presentar.
    with pytest.raises(CaseFileError) as exc:
        run(s.submit(env.cid, token))
    assert exc.value.code == "CASE_FILE_NOT_READY"

    flow_declarations = list(view["declarations"])
    view = run(s.update(env.cid, token, {
        "documents": {slot: {"confirm": True} for slot in ("dni", "constancia", "contrato")},
        "declarations": {code: True for code in flow_declarations},
    }, uuid.uuid4()))
    assert view["review"]["ready_to_submit"], [o for o in view["review"]["observations"] if o["level"] != "ok"]
    assert view["state"] == "ready_to_submit"

    view = run(s.submit(env.cid, token))
    sub = view["submission"]
    assert sub["number"].startswith("SIM-2228-") and "sin validez oficial" in sub["notice"]
    assert "No es una oblea real" in sub["certificates"]["oblea_qr_payload"]
    assert "http" not in sub["certificates"]["oblea_qr_payload"]
    assert view["state"] == "C_in_progress"
    view = run(s.update(env.cid, token, {"stage_acks": {f"C{i}": True for i in range(1, 7)}}, uuid.uuid4()))
    assert view["state"] == "completed"

    run(s.close(env.cid, token))
    assert env.conversations.rows[env.cid]["case_file"] is None


def test_only_sample_kit_files_are_accepted_and_extractions_are_cached(env):
    token = run(env.service.create(env.cid))["token"]
    with pytest.raises(CaseFileError) as exc:
        run(env.service.upload(env.cid, token, "dni", b"%PDF-1.4 un documento real"))
    assert exc.value.code == "NOT_SAMPLE_DOCUMENT" and env.llm.calls == []
    with pytest.raises(CaseFileError) as exc:
        run(env.service.upload(env.cid, token, "contrato", kit_bytes("dni_ok")))
    assert exc.value.code == "WRONG_DOCUMENT_SLOT"
    run(env.service.upload(env.cid, token, "dni", kit_bytes("dni_ok")))
    run(env.service.upload(env.cid, token, "dni", kit_bytes("dni_ok")))
    assert len(env.llm.calls) == 1  # la segunda vez sale del caché por hash
    assert env.llm.calls[0]["schema"] is SCHEMAS["dni"] and env.llm.calls[0]["attachments"][0].mime_type == "application/pdf"


def test_token_is_required_and_case_must_be_ready(env):
    token = run(env.service.create(env.cid))["token"]
    for bad in (None, "otro-token"):
        with pytest.raises(CaseFileError) as exc:
            run(env.service.get(env.cid, bad))
        assert exc.value.status == 403
    with pytest.raises(CaseFileError) as exc:
        run(env.service.create(env.cid))
    assert exc.value.code == "CASE_FILE_EXISTS"
    env.conversations.expired.add(env.cid)
    with pytest.raises(CaseFileError) as exc:
        run(env.service.get(env.cid, token))
    assert exc.value.status == 410 and env.conversations.rows[env.cid]["case_file"] is None

    not_ready = env.conversations.add({"address": "Corrientes 2500"}, {"activity": {"status": "ambiguous"}, "location": {"smp": SMP}})
    with pytest.raises(CaseFileError) as exc:
        run(env.service.create(not_ready))
    assert exc.value.code == "CASE_NOT_READY"


def test_wrong_address_contract_blocks_and_correcting_the_upload_fixes_it(env):
    token = run(env.service.create(env.cid))["token"]
    view = run(env.service.upload(env.cid, token, "contrato", kit_bytes("contrato_otra_direccion")))
    assert levels(view)["contract_address_same_parcel"] == "block"
    obs = next(o for o in view["review"]["observations"] if o["rule_id"] == "contract_address_same_parcel")
    assert "SMP" in obs["reason"] and obs["source"]["code"] == "F-03"
    view = run(env.service.upload(env.cid, token, "contrato", kit_bytes("contrato_ok")))
    assert levels(view)["contract_address_same_parcel"] == "ok"


def test_surface_over_limit_from_the_form_derives_the_case(env):
    token = run(env.service.create(env.cid))["token"]
    view = run(env.service.update(env.cid, token, {"surface_m2": 250}, uuid.uuid4()))
    assert view["state"] == "derived" and view["derivation"]["code"] == "CON_PLANO"
    assert levels(view)["express_surface"] == "block"


def test_summary_for_the_chat_has_no_personal_data(env):
    token = run(env.service.create(env.cid))["token"]
    run(env.service.update(env.cid, token, {"holder": {"nombre": "María", "apellido": "Ejemplo Muestra",
                                                       "dni": PERSONA["dni"], "cuit": PERSONA["cuit"]}}, uuid.uuid4()))
    run(env.service.upload(env.cid, token, "contrato", kit_bytes("contrato_vencido")))
    summary = env.conversations.rows[env.cid]["case_file"]["summary"]
    text = json.dumps(summary, ensure_ascii=False)
    for secret in (PERSONA["dni"], PERSONA["cuit"].replace("-", ""), "María", "Corrientes", SMP):
        assert secret not in text
    assert {"regla": "contract_in_force", "nivel": "block"}.items() <= next(
        o for o in summary["observaciones"] if o["regla"] == "contract_in_force").items()
