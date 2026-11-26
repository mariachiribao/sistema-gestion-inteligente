"""Evaluación del chat con Gemini real (fase 3 de 0.5.0).

Corre el ChatService real con el proveedor de IA configurado (.env), sin base de datos:
  - casos de /territory reales de producción (docs/api/ejemplo-chat-2 y 3); las condiciones de la
    vía exprés se recalculan con la función real (annotate_procedures) para cada superficie;
  - catálogo de rubros con los alias reales de cafetería (lógica real de resolve_from_text);
  - conversaciones y asistente en memoria (el RAG se evalúa aparte con scripts/eval_rag.py).

Cada turno de tests/chat_eval.jsonl verifica estado, tipo de respuesta, faltantes, rubro y
palabras que el texto debe (o no debe) contener. Imprime cada respuesta para revisarla a mano.

Uso:  python -m scripts.eval_chat [--only ID] [--model MODELO] [--pause SEGUNDOS]
(--pause: espera entre turnos para no superar el límite por minuto del plan gratuito.)
"""

from __future__ import annotations

import argparse
import asyncio
import copy
import json
import sys
import time
import uuid
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.core.config import settings  # noqa: E402
from app.integrations.ai.factory import build_providers  # noqa: E402
from app.rag.assistant import AssistantResult  # noqa: E402
from app.repositories.activity import ActivityRepository, normalize_activity  # noqa: E402
from app.services.chat import ChatService  # noqa: E402
from app.services.procedure_eligibility import annotate_procedures  # noqa: E402

DOCS = ROOT / "docs" / "api"
AMBIGUOUS = json.loads((DOCS / "ejemplo-chat-2-rubro-ambiguo.json").read_text(encoding="utf-8"))["case"]
RESOLVED = json.loads((DOCS / "ejemplo-chat-3-caso-resuelto.json").read_text(encoding="utf-8"))["case"]
ACTIVITIES = {"1.5": (10, "Alimentación en general y gastronomía"), "1.5.3": (13, "Alimentación en general para llevar")}
ALIASES = [
    ("1.5", "Cafetería"), ("1.5.3", "Cafetería"), ("1.5", "Café"), ("1.5.3", "Café"),
    ("1.5.3", "Cafetería para llevar"), ("1.5.3", "Café para llevar"), ("1.5.3", "Cafetería take away"),
    ("1.5.3", "Café take away"), ("1.5", "Cafetería con mesas"), ("1.5", "Café con mesas"),
    ("1.5", "Cafetería con consumo en el local"),
]
PROCEDURES = {10: "Declaración Responsable Con Plano", 13: "Declaración Responsable Exprés"}


class Catalog(ActivityRepository):
    async def _catalog(self):
        rows = []
        for code, (activity_id, name) in ACTIVITIES.items():
            base = {"id": activity_id, "code": code, "name": name, "category": "Comercial",
                    "mapping_status": "official", "source_version_id": 15, "alias_source_version_id": None}
            rows.append({**base, "matched_alias": name, "normalized_match": normalize_activity(name),
                         "match_kind": "canonical"})
            rows += [{**base, "matched_alias": a, "normalized_match": normalize_activity(a), "match_kind": "provisional"}
                     for c, a in ALIASES if c == code]
        return rows


class Territory:
    """Caso ambiguo o resuelto (1.5 con plano, 1.5.3 exprés), sin base ni USIG."""

    async def resolve(self, **kw: Any) -> dict[str, Any]:
        if kw.get("activity_code") in ACTIVITIES:
            code = kw["activity_code"]
            case = copy.deepcopy(RESOLVED)
            case["activity"].update(code=code, name=ACTIVITIES[code][1], id=ACTIVITIES[code][0])
            case["query"]["parameters"]["surface_m2"] = kw.get("surface_m2")
            if code == "1.5":
                case["procedure_type_mapping"].update(procedure_type_code="DDRR_CP", procedure_type_label=PROCEDURES[10])
                case["procedures"]["items"] = []
            warnings = annotate_procedures(case["procedures"]["items"], surface_m2=kw.get("surface_m2"),
                                           urban_rule={"catalogado": 0, "special_districts": []})
            case["warnings"] = list(dict.fromkeys([*case["warnings"], *warnings]))
        else:
            case = copy.deepcopy(AMBIGUOUS)
        if not kw.get("address_input"):
            case["location"] = None
        case["trace"]["query_run_id"] = str(uuid.uuid4())
        return case


class Mappings:
    async def for_activity(self, activity_id: int):
        return {"procedure_type_label": PROCEDURES.get(activity_id)}


class Assistant:
    async def answer(self, **kw):
        return AssistantResult("ok", "(respuesta del asistente RAG, evaluada en eval_rag)", model=None,
                               query_run_id=uuid.uuid4())


class Conversations:
    def __init__(self):
        self.data, self.turns, self.cases = {}, {}, {}

    async def create(self):
        cid = uuid.uuid4()
        self.data[cid] = {"id": cid, "slots": {}, "pending": {}, "current_case_run_id": None}
        self.turns[cid] = []
        return dict(self.data[cid])

    async def get(self, cid):
        return copy.deepcopy(self.data.get(cid))

    async def get_case(self, run_id):
        return copy.deepcopy(self.cases.get(run_id))

    async def save_turn(self, *, conversation_id, slots, pending, current_case_run_id, turn, linked_run_ids):
        self.data[conversation_id].update(slots=copy.deepcopy(slots), pending=copy.deepcopy(pending),
                                          current_case_run_id=current_case_run_id)
        self.turns[conversation_id].append(turn)
        return uuid.uuid4()

    async def recent_messages(self, cid, max_turns):
        return [(t["user_message"], t["reply_text"]) for t in self.turns[cid][-max_turns:]]

    async def count_calls_today_by_model(self, models):
        return {m: 0 for m in models}


class Runs:
    async def count_llm_answers_today(self, model=None):
        return 0


def check(body: dict[str, Any], expect: dict[str, Any]) -> list[str]:
    errors = []
    text = body["reply"]["text"].casefold()
    if "state" in expect and body["state"] != expect["state"]:
        errors.append(f"state={body['state']} (esperado {expect['state']})")
    if "kind" in expect and body["reply"]["kind"] != expect["kind"]:
        errors.append(f"kind={body['reply']['kind']} (esperado {expect['kind']})")
    if "missing" in expect and body["missing"] != expect["missing"]:
        errors.append(f"missing={body['missing']} (esperado {expect['missing']})")
    if "code" in expect:
        code = ((body.get("case") or {}).get("activity") or {}).get("code") or body.get("_code")
        if code != expect["code"]:
            errors.append(f"rubro={code} (esperado {expect['code']})")
    if expect.get("text_any") and not any(w.casefold() in text for w in expect["text_any"]):
        errors.append(f"el texto no menciona ninguno de {expect['text_any']}")
    for word in expect.get("text_none") or []:
        if word.casefold() in text:
            errors.append(f"el texto contiene «{word}»")
    if body["execution"]["fallback"]:
        errors.append("respondió el respaldo sin IA")
    return errors


async def run(only: str | None, model: str | None, pause: float = 0.0) -> int:
    if model:
        settings.gemini_chat_model = settings.gemini_extract_model = model
    settings.gemini_backup_model = ""  # se evalúa el modelo elegido, sin respaldo
    llm, _ = build_providers(settings)
    if llm is None:
        print("Sin proveedor de IA (AI_PROVIDER / GEMINI_API_KEY).")
        return 2
    conversations = Conversations()
    service = ChatService(settings, llm, territory_flow=Territory(), assistant=Assistant(), activities=Catalog(),
                          mappings=Mappings(), conversations=conversations, assistant_runs=Runs())
    lines = [json.loads(line) for line in (ROOT / "tests" / "chat_eval.jsonl").read_text(encoding="utf-8").splitlines()
             if line.strip()]
    total = failed = 0
    latencies: list[float] = []
    try:
        for conv in lines:
            if only and conv["id"] != only:
                continue
            print(f"\n=== {conv['id']} ===")
            cid, code = None, None
            for turn in conv["turns"]:
                await asyncio.sleep(pause)
                started = time.monotonic()
                body = await service.handle(conversation_id=cid, message=turn.get("message", ""),
                                            choice_option_id=turn.get("choice"), request_id=uuid.uuid4())
                latencies.append(time.monotonic() - started)
                cid = uuid.UUID(body["conversation_id"])
                if body["case"]:
                    conversations.cases[uuid.UUID(body["case"]["trace"]["query_run_id"])] = body["case"]
                    code = (body["case"].get("activity") or {}).get("code")
                body["_code"] = code
                errors = check(body, turn.get("expect") or {})
                total += 1
                failed += bool(errors)
                print(f"> {turn.get('message')}")
                print(f"  [{body['state']}/{body['reply']['kind']} missing={body['missing']} "
                      f"botones={[q['label'] for q in body['quick_replies']]} {latencies[-1]:.1f}s]")
                print(f"  {body['reply']['text']}")
                for error in errors:
                    print(f"  ✗ {error}")
    finally:
        await llm.close()
    latencies.sort()
    p50 = latencies[len(latencies) // 2] if latencies else 0
    p95 = latencies[min(len(latencies) - 1, int(len(latencies) * 0.95))] if latencies else 0
    print(f"\n{total - failed}/{total} turnos correctos · latencia p50 {p50:.1f}s p95 {p95:.1f}s")
    return 1 if failed else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--only")
    parser.add_argument("--model")
    parser.add_argument("--pause", type=float, default=0.0)
    args = parser.parse_args()
    raise SystemExit(asyncio.run(run(args.only, args.model, args.pause)))
