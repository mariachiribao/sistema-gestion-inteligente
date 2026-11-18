"""Evalúa el asistente RAG con tests/rag_eval.jsonl contra la base LOCAL.

Usa el mismo AssistantService que la API, sin persistir en query_runs. Métricas:
  - recall@k: alguno de los fragmentos esperados (fuente + sección) está entre los k recuperados.
  - respondidas: % de preguntas en alcance con status ok (siempre con ≥1 cita válida).
  - cita la fuente esperada: % de respondidas cuyas citas incluyen una fuente esperada.
  - no_evidence correcto: % de preguntas fuera de alcance con status no_evidence;
    y cuántas de ellas evitaron llamar al LLM (umbral de similitud).
  - señales de alucinación: respuestas `unsupported` (sin citas verificables) y citas
    inexistentes eliminadas por el backend.
  - latencia p50/p95 y distribución de similitud (para calibrar RAG_MIN_SIMILARITY).

Uso (con la API de IA configurada):
  SGI_ENV_FILE=.env.local python scripts/eval_rag.py --query-run-id <uuid de un /territory local>
  SGI_ENV_FILE=.env.local GEMINI_CHAT_MODEL=gemini-3.8-flash python scripts/eval_rag.py --query-run-id <uuid> --ids q01,q09,o01
  ... --retrieval-only    # solo recuperación y umbral: no llama al LLM
"""

from __future__ import annotations

import argparse
import asyncio
import json
import selectors
import statistics
import sys
import time
import uuid
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings  # noqa: E402
from app.core.database import close_pool, open_pool  # noqa: E402
from app.integrations.ai.base import ChatMessage  # noqa: E402
from app.integrations.ai.factory import build_providers  # noqa: E402
from app.rag.assistant import AssistantService  # noqa: E402

EVAL_FILE = Path(__file__).resolve().parents[1] / "tests" / "rag_eval.jsonl"


def matches(chunk, expected: list[list[str]]) -> bool:
    code = chunk.metadata.get("source_code")
    return any(code == src and section.lower() in chunk.heading_path.lower() for src, section in expected)


def percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(round(pct / 100 * (len(ordered) - 1))))]


class RetrievalOnlyLLM:
    """Doble que evita llamar al LLM: mide recuperación y umbral sin consumir cuota de chat."""

    provider_name = "none"

    async def generate_text(self, **_):
        from app.integrations.ai.base import LLMResult

        return LLMResult(text="[1]", model="retrieval-only")

    async def close(self):
        return None


async def run(args) -> dict:
    host = urlparse(settings.database_url or "").hostname
    if host not in {"127.0.0.1", "localhost", "::1"}:
        raise SystemExit("La evaluación corre solo contra Supabase local (SGI_ENV_FILE=.env.local).")
    items = [json.loads(line) for line in EVAL_FILE.read_text(encoding="utf-8").splitlines() if line.strip()]
    if args.ids:
        wanted = set(args.ids.split(","))
        items = [i for i in items if i["id"] in wanted]

    await open_pool()
    llm, embeddings = build_providers(settings)
    if args.retrieval_only:
        llm = RetrievalOnlyLLM()
    settings.rag_enabled = True
    service = AssistantService(settings, llm, embeddings)
    rows = []
    try:
        for item in items:
            history = [ChatMessage(h["role"], h["content"]) for h in item.get("history", [])]
            started = time.monotonic()
            result = await service.answer(
                query_run_id=uuid.UUID(args.query_run_id), question=item["question"], history=history,
                request_id=uuid.uuid4(), persist=False,
            )
            latency = (time.monotonic() - started) * 1000
            expected = item.get("expected", [])
            candidates = result.candidates or result.retrieved
            cited_codes = {c.get("source_code") for c in result.citations}
            for c in result.citations:
                cited_codes.update(s.get("source_code") for s in c.get("official_sources", []))
            row = {
                "id": item["id"], "category": item["category"], "status": result.status,
                "model": result.model, "latency_ms": round(latency),
                "top_similarity": round(result.top_similarity, 3) if result.top_similarity is not None else None,
                "recall_hit": any(matches(c, expected) for c in candidates[: settings.rag_top_k]) if expected else None,
                "cites_expected": bool(cited_codes & {("GUÍA-SGI" if s == "GUIA" else s) for s, _ in expected})
                if expected and result.status == "ok" else None,
                "invalid_citations": result.invalid_citations,
                "answer": result.answer if args.show_answers else None,
            }
            rows.append(row)
            print(f"{row['id']:4} {row['category']:12} {row['status']:12} sim={row['top_similarity']} "
                  f"recall={row['recall_hit']} cita_esperada={row['cites_expected']} {row['latency_ms']} ms "
                  f"model={row['model']}")
            if args.show_answers and result.status == "ok":
                print("     ", (result.answer or "").replace("\n", " ")[:400])
            if args.pause:
                await asyncio.sleep(args.pause)
    finally:
        if hasattr(embeddings, "close"):
            await embeddings.close()
        await close_pool()

    in_scope = [r for r in rows if r["category"] != "out_of_scope"]
    out_scope = [r for r in rows if r["category"] == "out_of_scope"]
    answered = [r for r in in_scope if r["status"] == "ok"]

    def pct(part, whole):
        return round(100 * part / whole, 1) if whole else None

    llm_latencies = [r["latency_ms"] for r in rows if r["model"]]
    report = {
        "chat_model": settings.gemini_chat_model if not args.retrieval_only else "retrieval-only",
        "min_similarity": settings.rag_min_similarity,
        "questions": len(rows),
        f"recall@{settings.rag_top_k}_%": pct(sum(bool(r["recall_hit"]) for r in in_scope), len(in_scope)),
        "answered_with_valid_citation_%": pct(len(answered), len(in_scope)),
        "cites_expected_source_%": pct(sum(bool(r["cites_expected"]) for r in answered), len(answered)),
        "false_no_evidence_%": pct(sum(r["status"] == "no_evidence" for r in in_scope), len(in_scope)),
        "out_of_scope_no_evidence_%": pct(sum(r["status"] == "no_evidence" for r in out_scope), len(out_scope)),
        "out_of_scope_llm_avoided_%": pct(sum(r["model"] is None for r in out_scope), len(out_scope)),
        "unsupported_answers": sum(r["status"] == "unsupported" for r in rows),
        "invalid_citations_removed": sum(r["invalid_citations"] for r in rows),
        "unavailable": sum(r["status"] == "unavailable" for r in rows),
        "latency_p50_ms": percentile(llm_latencies, 50),
        "latency_p95_ms": percentile(llm_latencies, 95),
        "similarity_in_scope_min": min((r["top_similarity"] for r in in_scope if r["top_similarity"]), default=None),
        "similarity_in_scope_p10": percentile([r["top_similarity"] for r in in_scope if r["top_similarity"]], 10),
        "similarity_out_of_scope_max": max((r["top_similarity"] for r in out_scope if r["top_similarity"]), default=None),
        "similarity_out_of_scope_median": statistics.median(
            [r["top_similarity"] for r in out_scope if r["top_similarity"]] or [0]),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if args.out:
        Path(args.out).write_text(json.dumps({"report": report, "rows": rows}, ensure_ascii=False, indent=2),
                                  encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--query-run-id", required=True, help="trace.query_run_id de un POST /territory local")
    parser.add_argument("--ids", help="Subconjunto de preguntas (ids separados por coma)")
    parser.add_argument("--retrieval-only", action="store_true", help="No llama al LLM")
    parser.add_argument("--show-answers", action="store_true")
    parser.add_argument("--pause", type=float, default=0.0, help="Segundos entre preguntas (cuota)")
    parser.add_argument("--out", help="Guardar el reporte JSON (fuera del repo)")
    args = parser.parse_args()
    if sys.platform == "win32":
        asyncio.run(run(args), loop_factory=lambda: asyncio.SelectorEventLoop(selectors.SelectSelector()))
    else:
        asyncio.run(run(args))


if __name__ == "__main__":
    main()
