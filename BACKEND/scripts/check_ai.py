"""Verifica la configuración de IA (Gemini) sin imprimir secretos.

Comprueba: API key presente (solo informa su largo), acceso a los modelos de chat
y extracción, salida JSON validada por esquema, y dimensión real de los embeddings
(incluido que un lote devuelva un vector por documento).

Cuida la cuota del plan gratuito: hace como máximo 4 llamadas.
Los textos enviados son de prueba (sin datos personales).

Uso:
    python scripts/check_ai.py                 # todo
    python scripts/check_ai.py --skip-chat     # solo extracción y embeddings
"""

from __future__ import annotations

import argparse
import asyncio
import math
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pydantic import BaseModel, ConfigDict  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.integrations.ai.base import AIProviderError, ChatMessage, EmbeddingInput  # noqa: E402
from app.integrations.ai.factory import build_providers  # noqa: E402


class Probe(BaseModel):
    model_config = ConfigDict(extra="forbid")
    actividad: str | None = None
    superficie_m2: float | None = None


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    return dot / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)))


async def main(skip_chat: bool) -> int:
    ok = True
    key = settings.gemini_key()
    print(f"AI_PROVIDER={settings.ai_provider}  EMBEDDING_PROVIDER={settings.embedding_provider}")
    print(f"GEMINI_API_KEY: {'definida (largo ' + str(len(key)) + ')' if key else 'NO definida'}")
    print(f"Modelos: chat={settings.gemini_chat_model}  extracción={settings.gemini_extract_model}  "
          f"embeddings={settings.embedding_model} (dim={settings.embedding_dimension})")
    llm, embeddings = build_providers(settings)
    if llm is None and embeddings is None:
        print("FAIL: no hay proveedor configurado.")
        return 1

    async def step(name, coro):
        nonlocal ok
        started = time.perf_counter()
        try:
            result = await coro
            print(f"  OK   {name} ({(time.perf_counter() - started) * 1000:.0f} ms)")
            return result
        except AIProviderError as exc:
            ok = False
            print(f"  FAIL {name}: {exc} (status={exc.status_code}, retryable={exc.retryable})")
        return None

    try:
        if llm is not None and not skip_chat:
            result = await step("chat", llm.generate_text(
                system="Respondé solo con la palabra pedida.",
                messages=[ChatMessage("user", "Decí 'listo'.")],
                max_output_tokens=256,
            ))
            if result:
                print(f"       modelo={result.model} tokens_in={result.usage.input_tokens} "
                      f"tokens_out={result.usage.output_tokens} finish={result.finish_reason}")

        if llm is not None:
            probe = await step("extracción JSON", llm.generate_json(
                system="Extraé la actividad y la superficie del texto. Si no están, usá null.",
                user="Quiero abrir una cafetería de 80 m2.",
                schema=Probe,
            ))
            if probe:
                print(f"       resultado={probe.model_dump()}")

        if embeddings is not None:
            query = await step("embedding de consulta", embeddings.embed_query("requisitos para habilitar una cafetería"))
            docs = await step("embeddings de documentos (lote de 2)", embeddings.embed_documents([
                EmbeddingInput("Para habilitar el local se tramita la habilitación exprés en TAD.", "Guía › Trámite"),
                EmbeddingInput("El Cuadro de Usos 3.3 define las mixturas permitidas.", "Código Urbanístico"),
            ]))
            if query and docs:
                dims = {len(query), *(len(d) for d in docs)}
                print(f"       dimensión real={sorted(dims)}  norma(consulta)={math.sqrt(sum(v * v for v in query)):.4f}")
                if dims != {settings.embedding_dimension}:
                    ok = False
                    print("  FAIL dimensión distinta a EMBEDDING_DIMENSION")
                similarity_docs = cosine(docs[0], docs[1])
                print(f"       sim(consulta, doc_trámite)={cosine(query, docs[0]):.3f}  "
                      f"sim(consulta, doc_código)={cosine(query, docs[1]):.3f}  sim(doc, doc)={similarity_docs:.3f}")
                if similarity_docs > 0.999:
                    ok = False
                    print("  FAIL el lote devolvió vectores idénticos (¿embedding agregado?)")
    finally:
        for client in {id(c): c for c in (llm, embeddings) if c is not None}.values():
            await client.close()

    print("RESULTADO:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skip-chat", action="store_true")
    raise SystemExit(asyncio.run(main(parser.parse_args().skip_chat)))
