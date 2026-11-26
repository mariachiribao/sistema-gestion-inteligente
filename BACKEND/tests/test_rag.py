"""RAG: chunker del corpus, validación de citas, contexto del caso y AssistantService (con dobles)."""

from __future__ import annotations

import asyncio
import uuid
from pathlib import Path

import pytest

from app.core.config import Settings
from app.integrations.ai.base import AIProviderError, AIQuotaError, ChatMessage, LLMResult
from app.rag import citations as cites
from app.rag.assistant import AssistantService, QueryRunNotFoundError
from app.rag.markdown_chunker import parse_corpus
from app.rag.prompting import SYSTEM_PROMPT, build_case_context, build_messages, is_generic_question, retrieval_query
from app.repositories.rag import RetrievedChunk
from app.services.llm_budget import LLMBudget

CORPUS = Path(__file__).resolve().parents[2] / "DATA" / "corpus" / "corpus_unificado_cafeteria_para_llevar.md"

MINI_CORPUS = """# Corpus
## Cómo está organizado este documento
Texto de organización que no debe ser un fragmento.
## 0\\. Fuentes oficiales del corpus
| codigo | nombre | organismo | versión / fecha | estado | url |
| :---- | :---- | :---- | :---- | :---- | :---- |
| F-03 | Resolución N° 96/AGC/25 | AGC | Boletín Oficial N° 7080, 14/03/2025 | Vigente | [https\\://bo.example/781370](https://bo.example/781370) |
## 1\\. Guía: paso a paso
### 1.1 Qué trámite corresponde
#### \\[GUÍA\\] Paso 7 — Iniciar el trámite exprés
Se inicia en TAD con miBA nivel 3, según la ficha oficial (F-05) y la Res. 96 (F-03).
## \\[F-03\\] Resolución N° 96/AGC/25
> - codigo: F-03
> - fecha\\_consulta: 05/11/2026
> - tipo: normativo
### \\[F-03\\] Anexo I
#### \\[F-03\\] Res. 96/AGC/25 · Anexo I · Art. 23 inc. a) — Declaración Responsable Exprés: condiciones
Artículo 23°- a) La superficie no supera los doscientos metros cuadrados y la actividad no está excluida.
"""


# --- chunker ---------------------------------------------------------------------

def test_chunker_extracts_sources_layers_articles_and_steps():
    parsed = parse_corpus(MINI_CORPUS)
    source = parsed.sources["F-03"]
    assert source.version == "Boletín Oficial N° 7080, 14/03/2025"
    assert source.url == "https://bo.example/781370" and source.kind == "normativo"
    assert source.consulted == "05/11/2026"
    guide, official = parsed.chunks
    assert guide.layer == "guia" and guide.metadata["step"] == 7
    assert guide.metadata["cited_sources"] == ["F-03", "F-05"]
    assert official.layer == "fuente" and official.metadata["article"] == "Art. 23 inc. a)"
    assert official.metadata["url"] == "https://bo.example/781370"
    assert official.heading_path.startswith("Resolución N° 96/AGC/25 › Anexo I › ")
    assert "organización" not in " ".join(c.content for c in parsed.chunks)
    assert "\\[" not in official.heading_path  # escapes de Markdown removidos


def test_chunker_splits_long_sections_with_overlap():
    long_body = "\n\n".join(f"Párrafo {i}. " + "texto " * 60 for i in range(12))
    corpus = MINI_CORPUS + "#### \\[F-03\\] Res. 96/AGC/25 · Art. 50 — Largo\n" + long_body + "\n"
    chunks = [c for c in parse_corpus(corpus, max_chars=1000).chunks if "Art. 50" in c.heading_path]
    assert len(chunks) > 1 and all(c.parts == len(chunks) for c in chunks)
    first_last_paragraph = chunks[0].content.split("\n\n")[-1]
    assert chunks[1].content.startswith(first_last_paragraph)  # 1 párrafo de solapamiento
    assert len({c.content_hash for c in chunks}) == len(chunks)


@pytest.mark.skipif(not CORPUS.exists(), reason="corpus no disponible")
def test_real_corpus_parses_all_sources_and_guide():
    parsed = parse_corpus(CORPUS.read_text(encoding="utf-8"))
    assert sorted(parsed.sources) == ["F-01", "F-03", "F-04", "F-05", "F-09", "F-10",
                                      "F-11", "F-12", "F-13", "F-14", "F-15", "F-16"]
    codes = {c.source_code for c in parsed.chunks}
    assert codes == set(parsed.sources) | {"GUIA"}
    assert len(parsed.chunks) > 200 and all(c.content.strip() for c in parsed.chunks)


# --- citas -------------------------------------------------------------------------

def test_invalid_citations_are_removed_and_valid_ones_kept():
    check = cites.validate_citations("Va por TAD [1][7]. Según el caso [caso] y [2, 9].", fragment_count=2)
    assert check.text == "Va por TAD [1]. Según el caso [caso] y [2]."
    assert check.cited_fragments == [1, 2] and check.cites_case and check.invalid_markers == 2
    assert check.has_valid_citations and check.has_content


def test_answer_with_only_markers_has_no_content():
    check = cites.validate_citations("[1] [2].", fragment_count=2)
    assert check.has_valid_citations and not check.has_content


def chunk(n: int, *, official: bool = True, code: str = "corpus_f03", display: str = "F-03",
          cited: list[str] | None = None, similarity: float = 0.8) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=n, heading_path=f"Fuente › Sección {n}", content=f"contenido {n}",
        metadata={"source_code": display, "cited_sources": cited or []},
        source_version_id=100 + n, source_code=code if official else "corpus_guia_sgi",
        display_code=display if official else "GUÍA-SGI", source_name=f"Fuente {n}",
        source_url="https://oficial.example" if official else None,
        authority_level="primary_normative" if official else "contextual",
        vector_rank=n, text_rank=None, similarity=similarity, score=0.03,
    )


def test_guide_citation_points_to_official_sources_and_sources_are_deduplicated():
    chunks = [chunk(1), chunk(2, official=False, cited=["F-03", "F-05"])]
    official = {
        "F-03": {"display_code": "F-03", "code": "corpus_f03", "name": "Res. 96", "url": "u3",
                 "source_version_id": 1, "related_source_code": "gcba_resolucion_96_agc_25"},
        "F-05": {"display_code": "F-05", "code": "corpus_f05", "name": "Ficha exprés", "url": "u5",
                 "source_version_id": 2, "related_source_code": "gcba_habilitacion_expres"},
    }
    check = cites.validate_citations("Paso [1][2]. Caso [caso].", 2)
    case_sources = [{"code": "gcba_resolucion_96_agc_25", "name": "Res. 96 (integrada)", "url": "u"}]
    citations = cites.build_citations(check, chunks, official, case_sources)
    guide = citations[1]
    assert guide["official"] is False and guide["label"] == "Síntesis del equipo basada en F-03, F-05"
    assert [s["source_code"] for s in guide["official_sources"]] == ["F-03", "F-05"]
    sources = cites.build_sources(check, chunks, official, {"corpus_f03": "gcba_resolucion_96_agc_25"}, case_sources)
    keys = [tuple(s["codes"]) for s in sources]
    # La Res. 96 aparece una sola vez (integrada + corpus), aunque la citen el caso, el fragmento y la guía.
    assert keys.count(("corpus_f03", "gcba_resolucion_96_agc_25")) == 1
    assert len(sources) == 2


# --- contexto del caso -----------------------------------------------------------------

PARENT = {
    "status": "resolved",
    "activity": {"code": "1.5.3", "name": "Alimentación en general para llevar", "confirmation_required": False},
    "location": {"address_normalized": "CORRIENTES AV. 2500", "smp": "009-028-010B", "latitude": -34.6},
    "territory": {"administrative": {"barrio": {"name": "Balvanera"}, "comuna": {"name": "Comuna 3"}},
                  "urbanism": {"mixturas": [4], "special_districts": []}},
    "compatibility": {"status": "compatible", "selected_mixtura": 4, "notes": []},
    "procedure_type_mapping": {"procedure_type_code": "DDRR_E", "procedure_type_label": "Exprés", "status": "confirmed"},
    "query": {"parameters": {"surface_m2": 40}},
    "sources": [{"code": "usig", "name": "USIG"}],
    "warnings": [],
}


def test_case_context_excludes_precise_location():
    context = build_case_context(PARENT)
    serialized = str(context)
    assert context["rubro"]["codigo"] == "1.5.3" and context["ubicacion"]["barrio"] == "Balvanera"
    assert context["tramite"]["tipo"] == "DDRR_E" and context["superficie_m2"] == 40
    for private in ("CORRIENTES", "009-028-010B", "-34.6"):
        assert private not in serialized


def test_retrieval_query_adds_previous_question_only_for_short_follow_ups():
    history = [ChatMessage("user", "¿Necesito el carnet de manipulador?"), ChatMessage("assistant", "Sí.")]
    assert retrieval_query("¿Y cuánto dura?", history) == "¿Y cuánto dura? | ¿Necesito el carnet de manipulador?"
    long_question = "¿Qué condiciones tiene que cumplir el local para poder hacer la habilitación exprés en CABA?"
    assert retrieval_query(long_question, history) == long_question


def test_generic_question_adds_case_topic_to_retrieval_only_when_it_has_no_topic_words():
    case = build_case_context(PARENT)
    query = retrieval_query("¿Qué tengo que hacer?", [], case)
    assert query.startswith("¿Qué tengo que hacer? | habilitación de actividad comercial")
    assert "Alimentación en general para llevar" in query and "Exprés" in query
    assert is_generic_question("¿Por dónde empiezo?") and is_generic_question("¿Qué necesito?")
    # Con palabras de tema (también las de fuera de alcance) no se agrega nada.
    for question in ("¿Cuál es la capital de Francia?", "Hola", "¿Qué documentación necesito?"):
        assert not is_generic_question(question)
        assert retrieval_query(question, [], case) == question
    assert not is_generic_question("¿?")


def test_case_context_includes_active_indicators_and_requirement_titles():
    parent = {
        **PARENT,
        "territory": {**PARENT["territory"], "urbanism": {
            "mixturas": [4], "special_districts": [],
            "indicators": {"catalogado": 2, "rh": False, "ensanche": False, "lep": True},
        }},
        "procedures": {"items": [{"name": "Habilitación", "requisitos": [
            {"title": "Usuario miBA nivel 3", "conditional": False},
            {"title": "Certificado de sobrecarga", "conditional": True},
        ]}]},
    }
    context = build_case_context(parent)
    assert context["indicadores_urbanisticos"] == {"catalogado": 2, "lep": True}
    assert context["procedimientos"] == [{"nombre": "Habilitación", "requisitos": [
        "Usuario miBA nivel 3", "Certificado de sobrecarga (si corresponde)"]}]
    # Sin indicadores activos la clave no aparece.
    assert "indicadores_urbanisticos" not in build_case_context(PARENT)


def test_system_prompt_sets_response_structure_and_plain_text():
    assert "Tu situación:" in SYSTEM_PROMPT and "Documentación:" in SYSTEM_PROMPT
    assert "sin negritas" in SYSTEM_PROMPT


def test_prompt_marks_question_and_fragments_as_data():
    messages = build_messages("¿Qué hago?", [], build_case_context(PARENT), [chunk(1)], 10_000)
    content = messages[-1].content
    assert "<pregunta>" in content and "<fragmentos>" in content and "[1] F-03" in content
    assert "009-028-010B" not in content


# --- AssistantService con dobles ---------------------------------------------------------

class FakeRuns:
    def __init__(self, parent=PARENT, conversation=None, llm_answers_today=0):
        self.parent, self.recorded = parent, []
        self.conversation = conversation or []
        self.llm_answers_today = llm_answers_today

    async def get_conversation(self, parent_query_run_id, max_turns):
        return self.conversation

    async def count_llm_answers_today(self, model=None):
        # Un número aplica a todos los modelos; un dict, por modelo.
        if isinstance(self.llm_answers_today, dict):
            return self.llm_answers_today.get(model, 0)
        return self.llm_answers_today


    async def get_parent_run(self, query_run_id):
        return None if self.parent is None else {"id": query_run_id, "response_json": self.parent, "activity_id": 1}

    async def record_run(self, **kwargs):
        self.recorded.append(kwargs)
        return uuid.uuid4()


class FakeUsage:
    """Uso de hoy por modelo, tomado de FakeRuns (las respuestas del asistente)."""

    def __init__(self, runs):
        self.runs = runs

    async def count_calls_today_by_model(self, models):
        return {m: await self.runs.count_llm_answers_today(m) for m in models}


class FakeRag:
    def __init__(self, chunks):
        self.chunks = chunks

    async def search(self, **_):
        return self.chunks

    async def sources_by_display_code(self, codes):
        return {}

    async def related_codes(self, codes):
        return {}


class FakeModels:
    async def id_for(self, *args):
        return 1

    async def ensure(self, *args, **kwargs):
        return 2


class FakeEmbeddings:
    provider_name, model, dimension = "gemini", "emb", 4

    async def embed_query(self, text):
        return [0.1, 0.2, 0.3, 0.4]


class FakeLLM:
    provider_name = "gemini"

    def __init__(self, text="Se tramita en TAD [1]. Tu rubro es 1.5.3 [caso].", error=None):
        self.text, self.error, self.calls = text, error, 0
        self.last_messages = []

    async def generate_text(self, **kwargs):
        self.calls += 1
        self.last_messages = kwargs.get("messages", [])
        if self.error:
            raise self.error
        return LLMResult(text=self.text, model="flash-lite")


def service(*, llm=None, chunks=None, parent=PARENT, rag_enabled=True, runs=None, embeddings=None,
            **settings_overrides):
    settings = Settings(_env_file=None, rag_enabled=rag_enabled, rag_min_similarity=0.68, **settings_overrides)
    runs = runs or FakeRuns(parent)
    svc = AssistantService(settings, llm or FakeLLM(), embeddings or FakeEmbeddings(),
                           rag=FakeRag(chunks or [chunk(1, similarity=0.85)]),
                           runs=runs, models=FakeModels(),
                           budget=LLMBudget(settings, conversations=FakeUsage(runs)))
    return svc, runs


def ask(svc, question="¿Dónde inicio el trámite?"):
    return asyncio.run(svc.answer(query_run_id=uuid.uuid4(), question=question, request_id=uuid.uuid4()))


def test_answer_ok_with_validated_citations_is_persisted():
    svc, runs = service()
    result = ask(svc)
    assert result.status == "ok" and result.model == "flash-lite"
    assert [c["n"] for c in result.citations] == [1, "caso"]
    record = runs.recorded[0]
    assert record["status"] == "completed" and record["chat_model_id"] == 2
    assert record["evidence"][0]["evidence_type"] == "document_chunk_cited"
    assert "question" not in record["request_payload"]  # solo largo de la pregunta en el payload


def test_low_similarity_returns_no_evidence_without_calling_llm():
    llm = FakeLLM()
    svc, runs = service(llm=llm, chunks=[chunk(1, similarity=0.55)])
    result = ask(svc, "¿Cuál es la capital de Francia?")
    assert result.status == "no_evidence" and llm.calls == 0 and result.citations == []
    assert runs.recorded[0]["status"] == "partial"


def test_answer_without_valid_citations_is_withheld():
    svc, _ = service(llm=FakeLLM("Seguro que sí, abrís mañana [9]."))
    result = ask(svc)
    assert result.status == "unsupported" and "abrís mañana" not in result.answer
    assert "ASSISTANT_ANSWER_WITHOUT_CITATIONS" in result.warnings


def test_model_declaring_no_evidence_maps_to_no_evidence():
    svc, _ = service(llm=FakeLLM("No encuentro esa información en las fuentes integradas."))
    assert ask(svc).status == "no_evidence"


def test_quota_exhausted_returns_unavailable_with_retry_hint():
    svc, _ = service(llm=FakeLLM(error=AIQuotaError("429", retry_after_seconds=30)))
    result = ask(svc)
    assert result.status == "unavailable" and result.retry_after_seconds == 30
    assert "AI_QUOTA_EXHAUSTED" in result.warnings


def test_provider_failure_returns_unavailable():
    svc, _ = service(llm=FakeLLM(error=AIProviderError("down", retryable=True)))
    assert ask(svc).status == "unavailable"


def test_disabled_rag_returns_unavailable():
    svc, _ = service(rag_enabled=False)
    result = ask(svc)
    assert result.status == "unavailable" and "ASSISTANT_DISABLED" in result.warnings


def test_unknown_query_run_raises():
    svc, _ = service(parent=None)
    with pytest.raises(QueryRunNotFoundError):
        ask(svc)


def test_conversation_comes_from_the_server():
    llm = FakeLLM()
    runs = FakeRuns(conversation=[("¿Necesito el carnet?", "Sí, el personal necesita el carnet [1].")])
    svc, _ = service(llm=llm, runs=runs)
    ask(svc, "¿Y cuánto dura?")
    roles = [m.role for m in llm.last_messages]
    assert roles == ["user", "assistant", "user"]
    assert llm.last_messages[0].content == "¿Necesito el carnet?"
    # Las citas de la respuesta previa remiten a otros fragmentos: no se reenvían.
    assert llm.last_messages[1].content == "Sí, el personal necesita el carnet."


def test_strip_markers_removes_fragment_and_case_citations():
    assert cites.strip_markers("Se tramita en TAD [1][3]. Tu rubro es 1.5.3 [caso].") == (
        "Se tramita en TAD. Tu rubro es 1.5.3."
    )
    assert cites.strip_markers("Ver [ 2, 4 ] y listo") == "Ver y listo"
    assert cites.strip_markers("Sin citas.") == "Sin citas."


def test_daily_llm_budget_blocks_generation_but_not_no_evidence():
    llm = FakeLLM()
    svc, runs = service(llm=llm, runs=FakeRuns(llm_answers_today=200), assistant_daily_llm_limit=200)
    result = ask(svc)
    assert result.status == "unavailable" and "ASSISTANT_DAILY_LIMIT_REACHED" in result.warnings
    assert llm.calls == 0 and runs.recorded[0]["status"] == "failed"
    unlimited, _ = service(llm=FakeLLM(), runs=FakeRuns(llm_answers_today=10_000), assistant_daily_llm_limit=0)
    assert ask(unlimited).status == "ok"


class ModelAwareLLM(FakeLLM):
    """Responde con el modelo pedido; los de `failing` fallan por cuota."""

    def __init__(self, failing=()):
        super().__init__()
        self.failing, self.models = set(failing), []

    async def generate_text(self, **kwargs):
        model = kwargs.get("model")
        self.models.append(model)
        if model in self.failing:
            raise AIQuotaError("429", retry_after_seconds=20)
        return LLMResult(text=self.text, model=model)


def test_backup_model_answers_when_primary_reaches_its_daily_limit():
    llm = ModelAwareLLM()
    svc, _ = service(llm=llm, runs=FakeRuns(llm_answers_today={"gemini-3.5-flash-lite": 200}),
                     assistant_daily_llm_limit=200, ai_backup_daily_limit=100)
    result = ask(svc)
    assert result.status == "ok" and result.model == "gemini-3.1-flash-lite"
    assert llm.models == ["gemini-3.1-flash-lite"] and "AI_BACKUP_MODEL_USED" in result.warnings


def test_backup_model_answers_when_primary_fails_and_both_failing_is_quota_message():
    llm = ModelAwareLLM(failing={"gemini-3.5-flash-lite"})
    result = ask(service(llm=llm)[0])
    assert result.status == "ok" and llm.models == ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]
    both = ModelAwareLLM(failing={"gemini-3.5-flash-lite", "gemini-3.1-flash-lite"})
    result = ask(service(llm=both)[0])
    assert result.status == "unavailable" and "AI_QUOTA_EXHAUSTED" in result.warnings
    assert result.retry_after_seconds == 20


class RecordingEmbeddings(FakeEmbeddings):
    def __init__(self):
        self.texts = []

    async def embed_query(self, text):
        self.texts.append(text)
        return await super().embed_query(text)


def test_personal_data_is_redacted_before_ai_and_storage():
    llm, embeddings = FakeLLM(), RecordingEmbeddings()
    svc, runs = service(llm=llm, embeddings=embeddings)
    result = ask(svc, "Mi DNI es 30.123.456 y mi correo ana@mail.com, ¿qué trámite hago?")
    assert "PERSONAL_DATA_REDACTED" in result.warnings
    sent = embeddings.texts[0] + " ".join(m.content for m in llm.last_messages) + runs.recorded[0]["question"]
    assert "30.123.456" not in sent and "ana@mail.com" not in sent and "[número]" in sent


def test_case_context_with_ambiguous_activity_is_not_presented_as_confirmed():
    parent = {**PARENT, "activity": {
        "status": "ambiguous", "input": "cafetería",
        "candidates": [{"code": "1.5", "name": "Alimentación en general y gastronomía"},
                       {"code": "1.5.3", "name": "Alimentación en general para llevar"}],
    }}
    rubro = build_case_context(parent)["rubro"]
    assert "confirmado" not in rubro and rubro["estado"].startswith("sin elegir")
    assert [c["codigo"] for c in rubro["candidatos"]] == ["1.5", "1.5.3"]
    # Rubro reconocido por alias provisional: pendiente de confirmación.
    pending = {**PARENT, "activity": {"code": "1.5.3", "name": "x", "confirmation_required": True}}
    assert build_case_context(pending)["rubro"]["confirmado"] is False
