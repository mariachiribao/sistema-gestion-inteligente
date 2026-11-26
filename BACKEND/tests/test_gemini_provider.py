"""GeminiProvider con un cliente falso: sin red ni API key real."""

from __future__ import annotations

import asyncio
import logging
from types import SimpleNamespace

import pytest
from google.genai import errors as genai_errors
from pydantic import BaseModel, ConfigDict

from app.integrations.ai import gemini as gemini_module
from app.integrations.ai.base import AIOutputError, AIProviderError, AIQuotaError, ChatMessage, EmbeddingInput
from app.integrations.ai.gemini import GeminiProvider


class FakeModels:
    def __init__(self) -> None:
        self.generate_responses: list = []
        self.embed_responses: list = []
        self.generate_calls: list[dict] = []
        self.embed_calls: list[dict] = []

    async def generate_content(self, **kwargs):
        self.generate_calls.append(kwargs)
        item = self.generate_responses.pop(0)
        if isinstance(item, BaseException):
            raise item
        return item

    async def embed_content(self, **kwargs):
        self.embed_calls.append(kwargs)
        item = self.embed_responses.pop(0)
        if isinstance(item, BaseException):
            raise item
        if callable(item):
            return item(kwargs)
        return item


def make_provider(dimension: int = 4, **kwargs) -> tuple[GeminiProvider, FakeModels]:
    models = FakeModels()
    client = SimpleNamespace(aio=SimpleNamespace(models=models))
    provider = GeminiProvider(
        api_key="", client=client, chat_model="chat-m", extract_model="extract-m",
        embedding_model="emb-m", embedding_dimension=dimension, timeout_seconds=2, **kwargs,
    )
    return provider, models


def text_response(text: str | None, finish: str = "STOP"):
    return SimpleNamespace(
        text=text,
        candidates=[SimpleNamespace(finish_reason=SimpleNamespace(name=finish))],
        usage_metadata=SimpleNamespace(prompt_token_count=11, candidates_token_count=7),
        prompt_feedback=None,
    )


def api_error(code: int):
    cls = genai_errors.ServerError if code >= 500 else genai_errors.ClientError
    return cls(code, {"error": {"code": code, "message": "x", "status": "S"}})


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    async def fast_sleep(_seconds):
        return None

    monkeypatch.setattr(gemini_module.asyncio, "sleep", fast_sleep)


def run(coro):
    return asyncio.run(coro)


# --- texto ----------------------------------------------------------------------

def test_generate_text_maps_roles_and_usage():
    provider, models = make_provider()
    models.generate_responses.append(text_response("Respuesta [1]"))
    result = run(provider.generate_text(
        system="sys", messages=[ChatMessage("user", "hola"), ChatMessage("assistant", "qué tal"), ChatMessage("user", "?")],
    ))
    assert result.text == "Respuesta [1]" and result.model == "chat-m"
    assert result.usage.input_tokens == 11 and result.finish_reason == "STOP"
    call = models.generate_calls[0]
    assert [c.role for c in call["contents"]] == ["user", "model", "user"]
    assert call["config"].system_instruction == "sys"
    assert call["config"].thinking_config.thinking_level.value.lower() == "low"


def test_does_not_retry_client_errors():
    provider, models = make_provider(max_retries=3)
    models.generate_responses += [api_error(400), text_response("nunca")]
    with pytest.raises(AIProviderError) as info:
        run(provider.generate_text(system="s", messages=[ChatMessage("user", "q")]))
    assert info.value.status_code == 400 and not info.value.retryable
    assert len(models.generate_calls) == 1


def test_gives_up_after_max_retries():
    provider, models = make_provider(max_retries=1)
    models.generate_responses += [api_error(503), api_error(503), text_response("tarde")]
    with pytest.raises(AIProviderError) as info:
        run(provider.generate_text(system="s", messages=[ChatMessage("user", "q")]))
    assert info.value.retryable
    assert len(models.generate_calls) == 2


def test_empty_or_blocked_response_raises_output_error():
    provider, models = make_provider()
    models.generate_responses.append(text_response(None, finish="SAFETY"))
    with pytest.raises(AIOutputError, match="SAFETY"):
        run(provider.generate_text(system="s", messages=[ChatMessage("user", "q")]))


def test_logs_never_include_prompt_content(caplog):
    provider, models = make_provider(max_retries=1)
    models.generate_responses += [api_error(503), text_response("respuesta secreta")]
    with caplog.at_level(logging.INFO, logger="app.integrations.ai.gemini"):
        run(provider.generate_text(system="sistema secreto", messages=[ChatMessage("user", "dato personal 1234")]))
    joined = " ".join(record.getMessage() for record in caplog.records)
    assert "gemini_call" in joined
    for secret in ("sistema secreto", "dato personal", "respuesta secreta"):
        assert secret not in joined


# --- JSON -----------------------------------------------------------------------

class Extract(BaseModel):
    model_config = ConfigDict(extra="forbid")
    actividad: str | None = None


def test_generate_json_validates_schema_and_uses_extract_model():
    provider, models = make_provider()
    models.generate_responses.append(text_response('{"actividad": "cafetería"}'))
    result = run(provider.generate_json(system="s", user="quiero una cafetería", schema=Extract))
    assert result == Extract(actividad="cafetería")
    call = models.generate_calls[0]
    assert call["model"] == "extract-m"
    assert call["config"].response_mime_type == "application/json"
    assert call["config"].response_json_schema["additionalProperties"] is False


def test_generate_json_rejects_out_of_schema_output():
    provider, models = make_provider()
    models.generate_responses.append(text_response('{"actividad": "x", "inventado": 1}'))
    with pytest.raises(AIOutputError):
        run(provider.generate_json(system="s", user="u", schema=Extract))


def test_generate_json_without_retries_fails_fast_so_the_chat_can_use_the_backup():
    provider, models = make_provider(max_retries=2)
    models.generate_responses += [api_error(503), text_response('{"actividad": "x"}')]
    with pytest.raises(AIProviderError):
        run(provider.generate_json(system="s", user="u", schema=Extract, max_retries=0))
    assert len(models.generate_calls) == 1


# --- embeddings -------------------------------------------------------------------

def embed_response(vectors):
    return SimpleNamespace(embeddings=[SimpleNamespace(values=v) for v in vectors])


def test_query_embedding_uses_documented_task_prefix_without_task_type():
    provider, models = make_provider(dimension=2)
    models.embed_responses.append(embed_response([[3.0, 4.0]]))
    vector = run(provider.embed_query("¿necesito profesional?"))
    assert vector == pytest.approx([0.6, 0.8])  # normalizado L2
    call = models.embed_calls[0]
    assert call["contents"] == "task: search result | query: ¿necesito profesional?"
    assert call["config"].output_dimensionality == 2
    assert call["config"].task_type is None


def test_document_embeddings_one_content_per_document_in_batches():
    provider, models = make_provider(dimension=2, embedding_batch_size=2)
    models.embed_responses += [
        lambda kw: embed_response([[1.0, 0.0]] * len(kw["contents"])),
        lambda kw: embed_response([[0.0, 1.0]] * len(kw["contents"])),
    ]
    items = [EmbeddingInput("texto a", "Guía › Paso 1"), EmbeddingInput("texto b"), EmbeddingInput("texto c", "  ")]
    vectors = run(provider.embed_documents(items))
    assert vectors == [[1.0, 0.0], [1.0, 0.0], [0.0, 1.0]]
    first_batch = models.embed_calls[0]["contents"]
    assert len(first_batch) == 2  # un Content por documento → un vector por documento
    assert first_batch[0].parts[0].text == "title: Guía › Paso 1 | text: texto a"
    assert first_batch[1].parts[0].text == "title: none | text: texto b"
    assert models.embed_calls[1]["contents"][0].parts[0].text == "title: none | text: texto c"


def test_embedding_dimension_mismatch_is_rejected():
    provider, models = make_provider(dimension=1024)
    models.embed_responses.append(embed_response([[0.1] * 3072]))
    with pytest.raises(AIOutputError, match="3072"):
        run(provider.embed_query("q"))


def test_aggregated_embedding_is_detected():
    provider, models = make_provider(dimension=2)
    models.embed_responses.append(embed_response([[1.0, 0.0]]))  # 1 vector para 2 documentos
    with pytest.raises(AIOutputError, match="Se esperaban 2"):
        run(provider.embed_documents([EmbeddingInput("a"), EmbeddingInput("b")]))


# --- cadena de modelos de chat y cuota (429) ----------------------------------------------

def test_chat_chain_moves_to_next_model_without_retrying_primary_and_records_attempts():
    provider, models = make_provider(max_retries=2, chat_fallback_models=["m2", "m3"])
    models.generate_responses += [api_error(504), api_error(429), text_response("desde m3")]
    result = run(provider.generate_text(system="s", messages=[ChatMessage("user", "q")]))
    assert result.text == "desde m3" and result.model == "m3"
    assert [c["model"] for c in models.generate_calls] == ["chat-m", "m2", "m3"]
    assert [(a.model, a.outcome, a.status_code) for a in result.attempts] == [
        ("chat-m", "error", 504), ("m2", "quota", 429), ("m3", "ok", None),
    ]
    assert result.latency_ms is not None and result.usage.output_tokens == 7


def test_quota_exhausted_fails_fast_without_retries_when_chain_is_empty():
    provider, models = make_provider(max_retries=3)
    models.generate_responses += [api_error(429), text_response("nunca")]
    with pytest.raises(AIQuotaError) as info:
        run(provider.generate_text(system="s", messages=[ChatMessage("user", "q")]))
    assert len(models.generate_calls) == 1  # sin esperas largas: se informa "reintentar más tarde"
    assert [(a.model, a.outcome) for a in info.value.attempts] == [("chat-m", "quota")]


def test_last_model_of_chain_retries_transient_5xx_once():
    provider, models = make_provider(max_retries=2)
    models.generate_responses += [api_error(503), text_response("ok")]
    assert run(provider.generate_text(system="s", messages=[ChatMessage("user", "q")])).text == "ok"
    assert len(models.generate_calls) == 2


def test_chain_stops_on_non_retryable_client_error():
    provider, models = make_provider(chat_fallback_models=["m2"])
    models.generate_responses += [api_error(400), text_response("no")]
    with pytest.raises(AIProviderError) as info:
        run(provider.generate_text(system="s", messages=[ChatMessage("user", "q")]))
    assert info.value.status_code == 400 and len(models.generate_calls) == 1


def test_explicit_model_does_not_use_chain():
    provider, models = make_provider(max_retries=1, chat_fallback_models=["m2"])  # explícito = último
    models.generate_responses += [api_error(503), text_response("ok")]
    result = run(provider.generate_text(system="s", messages=[ChatMessage("user", "q")], model="otro-m"))
    assert result.model == "otro-m" and [c["model"] for c in models.generate_calls] == ["otro-m", "otro-m"]


def test_chain_ignores_duplicates_and_primary():
    provider, _ = make_provider(chat_fallback_models=["chat-m", " m2 ", "m2", ""])
    assert provider.chat_fallback_models == ("m2",)


def test_embeddings_wait_out_rate_limit_429():
    provider, models = make_provider(dimension=2, max_retries=2)
    models.embed_responses += [api_error(429), embed_response([[1.0, 0.0]])]
    assert run(provider.embed_query("q")) == [1.0, 0.0]
    assert len(models.embed_calls) == 2


def test_settings_parse_fallback_chain(monkeypatch):
    from app.core.config import Settings

    for name in ("GEMINI_CHAT_MODEL", "GEMINI_CHAT_FALLBACK_MODELS"):
        monkeypatch.delenv(name, raising=False)
    settings = Settings(_env_file=None, gemini_chat_fallback_models=" a, b ,,a ")
    assert settings.gemini_chat_fallback_list() == ["a", "b", "a"]
    defaults = Settings(_env_file=None)
    assert defaults.gemini_chat_model == "gemini-3.5-flash-lite"
    assert defaults.gemini_chat_fallback_list() == []


def test_embedding_quota_wait_honors_provider_retry_delay(monkeypatch):
    waits = []

    async def record_sleep(seconds):
        waits.append(seconds)

    monkeypatch.setattr(gemini_module.asyncio, "sleep", record_sleep)
    provider, models = make_provider(dimension=2, max_retries=2)
    quota = genai_errors.ClientError(
        429, {"error": {"code": 429, "message": "Please retry in 23.9s.", "status": "RESOURCE_EXHAUSTED",
                        "details": [{"retryDelay": "23s"}]}})
    models.embed_responses += [quota, embed_response([[1.0, 0.0]])]
    assert run(provider.embed_query("q")) == [1.0, 0.0]
    assert len(waits) == 1 and 23 <= waits[0] <= 26  # espera sugerida + jitter, no el backoff de 1-8 s


def test_chat_never_waits_on_quota(monkeypatch):
    waits = []

    async def record_sleep(seconds):
        waits.append(seconds)

    monkeypatch.setattr(gemini_module.asyncio, "sleep", record_sleep)
    provider, models = make_provider(max_retries=2)
    models.generate_responses += [api_error(429), text_response("nunca")]
    with pytest.raises(AIQuotaError):
        run(provider.generate_text(system="s", messages=[ChatMessage("user", "q")]))
    assert waits == []


def test_chat_timeout_moves_on_in_chain_and_retries_once_on_last_model():
    provider, models = make_provider(max_retries=2, chat_fallback_models=["m2"])
    models.generate_responses += [asyncio.TimeoutError(), text_response("desde m2")]
    result = run(provider.generate_text(system="s", messages=[ChatMessage("user", "q")]))
    assert result.model == "m2" and [c["model"] for c in models.generate_calls] == ["chat-m", "m2"]
    assert result.attempts[0].outcome == "timeout"

    provider, models = make_provider(max_retries=2)  # sin cadena: el único modelo es el último
    models.generate_responses += [asyncio.TimeoutError(), text_response("al reintentar")]
    assert run(provider.generate_text(system="s", messages=[ChatMessage("user", "q")])).text == "al reintentar"

    provider, models = make_provider(max_retries=2)
    models.generate_responses += [asyncio.TimeoutError(), asyncio.TimeoutError(), text_response("nunca")]
    with pytest.raises(AIProviderError):
        run(provider.generate_text(system="s", messages=[ChatMessage("user", "q")]))
    assert len(models.generate_calls) == 2  # un solo reintento: peor caso 2 × timeout


def test_chat_last_model_retries_once_for_504_and_503():
    for code in (504, 503):
        provider, models = make_provider(max_retries=2)
        models.generate_responses += [api_error(code), api_error(code), text_response("nunca")]
        with pytest.raises(AIProviderError):
            run(provider.generate_text(system="s", messages=[ChatMessage("user", "q")]))
        assert len(models.generate_calls) == 2


def test_quota_pauses_the_model_so_next_calls_fail_fast_and_chain_skips_it():
    provider, models = make_provider(chat_fallback_models=["m2"])
    models.generate_responses += [api_error(429), text_response("desde m2"), text_response("otra vez m2")]
    assert run(provider.generate_text(system="s", messages=[ChatMessage("user", "q")])).model == "m2"
    # El principal quedó en pausa: la llamada siguiente no lo consulta y va directo al respaldo.
    result = run(provider.generate_text(system="s", messages=[ChatMessage("user", "q")]))
    assert result.model == "m2" and [c["model"] for c in models.generate_calls] == ["chat-m", "m2", "m2"]
    assert result.attempts[0].outcome == "quota"


def test_generate_json_with_attachment_sends_bytes_and_logs_no_content(caplog):
    from app.integrations.ai.base import Attachment

    provider, models = make_provider()
    models.generate_responses.append(text_response('{"actividad": "cafetería"}'))
    secret = b"%PDF-1.4 contenido secreto del documento"
    with caplog.at_level(logging.INFO, logger="app.integrations.ai.gemini"):
        result = run(provider.generate_json(system="s", user="extraé los datos", schema=Extract,
                                            attachments=[Attachment("application/pdf", secret)]))
    assert result == Extract(actividad="cafetería")
    parts = models.generate_calls[0]["contents"]
    assert parts[0].inline_data.data == secret and parts[0].inline_data.mime_type == "application/pdf"
    assert parts[-1].text == "extraé los datos"
    joined = " ".join(record.getMessage() for record in caplog.records)
    assert "contenido secreto" not in joined and "application/pdf" in joined
    assert "contenido secreto" not in repr(Attachment("application/pdf", secret))
