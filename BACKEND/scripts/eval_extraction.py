"""Evaluación de la lectura de documentos del kit de muestra con Gemini real.

Corre el DocumentExtractionService real con el proveedor configurado (.env), sin base de datos:
cada documento del kit (`sample_kit/manifest.json`) se lee con la IA y se compara con los campos
esperados del manifiesto. Después se aplican las reglas deterministas reales para verificar que
cada error a propósito del kit se detecte con la regla esperada.

Métricas:
  - exactitud por campo (normalizado) y por tipo de documento;
  - legibilidad (legible, campos ilegibles) y marca de muestra vista;
  - detección de errores a propósito (regla esperada en block o review);
  - llamadas a la IA, aciertos de caché (segunda pasada) y latencia p50/p95.

Uso:  python -m scripts.eval_extraction [--only ID] [--model MODELO] [--pause SEGUNDOS] [--persist]
--persist: guarda las lecturas en `document_extractions` (base de .env / SGI_ENV_FILE), así el kit
queda en caché antes de una demo y la API no vuelve a llamar a la IA.
Gasta una llamada por documento (8 con el kit actual). La segunda pasada sale del caché (0 llamadas).
"""

from __future__ import annotations

import argparse
import asyncio
import copy
import json
import statistics
import sys
import time
import uuid
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.core.config import settings  # noqa: E402
from app.integrations.ai.factory import build_providers  # noqa: E402
from app.services.case_flow import load_flow  # noqa: E402
from app.services.case_rules import RuleContext, digits, evaluate, names_match, norm_text  # noqa: E402
from app.services.document_extraction import DocumentExtractionService  # noqa: E402
from app.services.llm_budget import LLMBudget  # noqa: E402
from app.services.procedure_eligibility import annotate_procedures  # noqa: E402
from app.services.sample_kit import KIT_DIR, manifest  # noqa: E402

CASE = json.loads((ROOT / "docs/api/ejemplo-chat-3-caso-resuelto.json").read_text(encoding="utf-8"))["case"]
SMP = CASE["location"]["smp"]


class MemoryRepo:
    def __init__(self) -> None:
        self.rows: dict[str, dict[str, Any]] = {}

    async def get_by_hash(self, sha256, schema_version):
        return copy.deepcopy(self.rows.get(sha256))

    async def insert(self, *, sha256, schema_version, kit_item_id, doc_type, model, fields, latency_ms):
        self.rows[sha256] = {"id": uuid.uuid4(), "sha256": sha256, "schema_version": schema_version, "kit_item_id": kit_item_id,
                             "doc_type": doc_type, "model": model, "fields": fields, "latency_ms": latency_ms}
        return copy.deepcopy(self.rows[sha256])


class NoBudget:
    async def count_calls_today_by_model(self, models):
        return {m: 0 for m in models}


def field_ok(name: str, expected: Any, got: Any) -> bool:
    if name in ("numero", "cuit"):
        return digits(expected) == digits(got)
    if name in ("nombre", "apellido"):
        return names_match(expected, got)
    if name == "domicilio":
        return all(t in norm_text(got) for t in norm_text(expected).replace("av ", "").split())
    if name == "superficie_m2":
        return got is not None and abs(float(got) - float(expected)) < 0.5
    if name == "fin":
        return str(got or "") == str(expected)
    return got == expected


def compare(item: dict[str, Any], fields: dict[str, Any]) -> dict[str, bool]:
    expected = item["expected_fields"]
    mapping = {"fin": "fecha_fin"}
    return {name: field_ok(name, value, fields.get(mapping.get(name, name))) for name, value in expected.items()}


def detected_errors(item: dict[str, Any], fields: dict[str, Any], persona: dict[str, Any]) -> dict[str, str]:
    """Aplica las reglas reales con este documento y los demás del kit correctos."""
    flow = load_flow()
    case = copy.deepcopy(CASE)
    premises = {"has_mezzanine": False, "location_type": "ninguna", "accessibility_compliant": True,
                "sells_excluded_products": False, "requires_specific_regime": False}
    annotate_procedures(case["procedures"]["items"], surface_m2=40, urban_rule={"catalogado": 0, "special_districts": []},
                        premises=premises, compatibility=case["compatibility"])
    slot = item["slot"]
    docs = {slot: fields}
    meta = {slot: {"confirmed_at": "x"}}
    if slot == "contrato":
        smp = SMP if "2500" in str(fields.get("domicilio")) else "otra-parcela"
        meta[slot]["address_check"] = {"status": "same" if smp == SMP else "different", "smp": smp}
    holder = {"kind": "humana", "nombre": persona["nombre"], "apellido": persona["apellido"],
              "dni": persona["dni"], "cuit": digits(persona["cuit"])}
    ctx = RuleContext(flow=flow, case=case, slots={"surface_m2": 40, **premises},
                      case_file={"holder": holder, "documents": meta, "declarations": {}},
                      documents=docs, today=date(2026, 11, 25))
    levels = {o["rule_id"]: o["level"] for o in evaluate(ctx)["observations"]}
    return {rule: levels.get(rule, "—") for rule in item["expected_errors"]}


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only")
    parser.add_argument("--model")
    parser.add_argument("--pause", type=float, default=4.0)
    parser.add_argument("--persist", action="store_true")
    args = parser.parse_args()
    if args.model:
        settings.gemini_extract_model = args.model
    llm, _ = build_providers(settings)
    if llm is None:
        print("Sin proveedor de IA configurado (GEMINI_API_KEY).")
        return 2
    repo: Any = MemoryRepo()
    if args.persist:
        from app.core.database import open_pool
        from app.repositories.document_extractions import DocumentExtractionRepository

        await open_pool()
        repo = DocumentExtractionRepository()
    service = DocumentExtractionService(settings, llm, repository=repo, budget=LLMBudget(settings, conversations=NoBudget()))
    data = manifest()
    items = [i for i in data["items"] if not args.only or i["id"] == args.only]

    latencies: list[int] = []
    per_type: dict[str, list[bool]] = {}
    errors_ok = errors_total = 0
    for index, item in enumerate(items):
        if index:
            await asyncio.sleep(args.pause)
        started = time.monotonic()
        result = await service.extract(item["slot"], (KIT_DIR / item["file"]).read_bytes())
        latencies.append(int((time.monotonic() - started) * 1000))
        fields = result["fields"]
        checks = compare(item, fields)
        per_type.setdefault(item["slot"], []).extend(checks.values())
        detected = detected_errors(item, fields, data["persona"])
        ok_errors = sum(1 for level in detected.values() if level in ("block", "review"))
        errors_ok += ok_errors
        errors_total += len(detected)
        mark = "OK " if all(checks.values()) and ok_errors == len(detected) else "ERR"
        print(f"{mark} {item['id']:<26} campos {sum(checks.values())}/{len(checks)} "
              f"legible={fields.get('legible')} muestra={fields.get('tiene_marca_muestra')} "
              f"ilegibles={fields.get('campos_ilegibles')} errores={detected} {latencies[-1]} ms")
        if not all(checks.values()):
            print(f"     leído: {json.dumps({k: v for k, v in fields.items() if k not in ('legible', 'campos_ilegibles')}, ensure_ascii=False)}")

    # Segunda pasada: todo debe salir del caché (0 llamadas).
    cached = sum([1 for item in items if (await service.extract(item["slot"], (KIT_DIR / item["file"]).read_bytes())).get("cached")])
    total_fields = sum(len(v) for v in per_type.values())
    good_fields = sum(sum(v) for v in per_type.values())
    print("\nResumen")
    print(f"  campos correctos: {good_fields}/{total_fields} ({100 * good_fields / max(1, total_fields):.0f} %)")
    for slot, values in per_type.items():
        print(f"    {slot:<11} {sum(values)}/{len(values)}")
    print(f"  errores a propósito detectados: {errors_ok}/{errors_total}")
    print(f"  llamadas a la IA: {len(items)} · aciertos de caché en la segunda pasada: {cached}/{len(items)}")
    if latencies:
        p95 = sorted(latencies)[max(0, int(len(latencies) * 0.95) - 1)]
        print(f"  latencia p50/p95: {statistics.median(latencies):.0f} / {p95} ms")
    await llm.close()
    if args.persist:
        from app.core.database import close_pool

        await close_pool()
    return 0 if good_fields == total_fields and errors_ok == errors_total else 1


if __name__ == "__main__":
    if sys.platform == "win32":
        # psycopg async no funciona con el loop Proactor de Windows (igual que scripts/run_local.py).
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    raise SystemExit(asyncio.run(main()))
