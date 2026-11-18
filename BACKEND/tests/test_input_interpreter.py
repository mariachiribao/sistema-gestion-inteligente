"""El intérprete usa un LLMProvider y valida cada mención contra el texto original."""

from __future__ import annotations

import asyncio

import pytest

from app.integrations.ai.base import AIOutputError, AIProviderError
from app.services.input_interpreter import InputInterpreterError, InputInterpreterService, RawInputCandidates


class FakeLLM:
    provider_name = "fake"

    def __init__(self, result=None, error=None):
        self.result, self.error, self.calls = result, error, []

    async def generate_json(self, *, system, user, schema, model=None, timeout_seconds=None):
        self.calls.append({"user": user, "schema": schema, "model": model})
        if self.error:
            raise self.error
        return self.result


QUERY = "Quiero abrir una cafetería en Corrientes 2500, el local tiene 80 m2"


def test_sends_only_the_query_text_and_validates_mentions():
    llm = FakeLLM(RawInputCandidates.model_validate({
        "activity_candidates": [
            {"text": "cafetería", "evidence": "abrir una cafetería"},
            {"text": "restaurante", "evidence": "un restaurante"},  # no está en el texto → se rechaza
        ],
        "address_candidate": {"text": "Corrientes 2500", "evidence": "en Corrientes 2500"},
        "surface_m2": {"value": 80, "evidence": "80 m2"},
    }))
    result = asyncio.run(InputInterpreterService(llm, model="extract-m").interpret(f"  {QUERY}  "))
    assert llm.calls == [{"user": QUERY, "schema": RawInputCandidates, "model": "extract-m"}]
    assert [a["text"] for a in result["activity_candidates"]] == ["cafetería"]
    assert result["address_candidate"]["value"]
    assert result["surface_m2"] == 80
    assert result["rejected_candidate_count"] == 1


def test_invented_number_is_rejected():
    llm = FakeLLM(RawInputCandidates.model_validate({"surface_m2": {"value": 120, "evidence": "80 m2"}}))
    result = asyncio.run(InputInterpreterService(llm).interpret(QUERY))
    assert result["surface_m2"] is None and result["rejected_candidate_count"] == 1


@pytest.mark.parametrize("error", [AIOutputError("bad"), AIProviderError("down", retryable=True)])
def test_provider_failures_become_interpreter_errors(error):
    with pytest.raises(InputInterpreterError):
        asyncio.run(InputInterpreterService(FakeLLM(error=error)).interpret(QUERY))


def test_without_provider_raises_so_the_flow_falls_back():
    with pytest.raises(InputInterpreterError):
        asyncio.run(InputInterpreterService(None).interpret(QUERY))


def test_empty_text_does_not_call_the_provider():
    llm = FakeLLM()
    assert asyncio.run(InputInterpreterService(llm).interpret("   "))["activity_candidates"] == []
    assert llm.calls == []


def test_personal_data_never_reaches_the_provider():
    llm = FakeLLM(RawInputCandidates.model_validate({}))
    asyncio.run(InputInterpreterService(llm).interpret("Soy Ana, DNI 30.123.456, quiero abrir un café en Corrientes 2500"))
    assert "30.123.456" not in llm.calls[0]["user"] and "Corrientes 2500" in llm.calls[0]["user"]
