"""Definición declarativa del trámite simulado (flujo versionado en el repo).

El flujo (`app/flows/<id>.v<version>.json`) describe etapas, pasos (mapeados a los 18 pasos del
corpus §1), campos, documentos, declaraciones juradas, reglas con su fuente, costo y derivaciones.
Las reglas se implementan en `app/services/case_rules.py` y se referencian por `id`; los tests
(`tests/test_flow_definition.py`) verifican que todo id y toda fuente existan.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

FLOWS_DIR = Path(__file__).resolve().parents[1] / "flows"
DEFAULT_FLOW_ID = "ddrr_expres_1_5_3"
DEFAULT_FLOW_VERSION = 1

Level = Literal["ok", "review", "block"]


class SourceRef(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str
    ref: str


class SourceInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str
    version: str


class Stage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    title: str


class Step(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    stage: str
    corpus_steps: list[int]
    mode: Literal["simulated", "system", "informative", "checklist"]
    title: str
    description: str
    sources: list[SourceRef] = Field(min_length=1)
    url: str | None = None
    fields: list[str] = Field(default_factory=list)
    documents: list[str] = Field(default_factory=list)
    rules: list[str] = Field(default_factory=list)


class DocumentSlot(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str
    required: bool
    required_when: str | None = None
    step: str


class Declaration(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str
    text: str
    source: SourceRef
    required_when: str | None = None


class RuleDef(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    level_on_fail: Level
    source: SourceRef
    description: str


class Derivation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str
    when: str
    title: str
    text: str
    url: str
    source: SourceRef


class Cost(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["free", "fee"]
    label: str
    basis: str
    source: SourceRef


class Flow(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    version: int
    title: str
    activity_code: str
    procedure_type_code: str
    tad_tramite: int
    real_procedure_url: str
    simulation_notice: str
    documents_notice: str
    verification_notice: str
    corpus: str
    cost: Cost
    sources: dict[str, SourceInfo]
    stages: list[Stage]
    steps: list[Step]
    documents: dict[str, DocumentSlot]
    declarations: list[Declaration]
    rules: list[RuleDef]
    derivations: list[Derivation]

    @property
    def key(self) -> str:
        return f"{self.id}@{self.version}"

    def rule(self, rule_id: str) -> RuleDef:
        for rule in self.rules:
            if rule.id == rule_id:
                return rule
        raise KeyError(rule_id)

    @model_validator(mode="after")
    def _consistent(self) -> "Flow":
        stage_ids = {s.id for s in self.stages}
        rule_ids = {r.id for r in self.rules}
        step_ids = {s.id for s in self.steps}
        refs: list[SourceRef] = [self.cost.source, *(d.source for d in self.declarations),
                                 *(r.source for r in self.rules), *(d.source for d in self.derivations)]
        for step in self.steps:
            if step.stage not in stage_ids:
                raise ValueError(f"paso {step.id}: etapa inexistente {step.stage}")
            for rule_id in step.rules:
                if rule_id not in rule_ids:
                    raise ValueError(f"paso {step.id}: regla inexistente {rule_id}")
            for slot in step.documents:
                if slot not in self.documents:
                    raise ValueError(f"paso {step.id}: documento inexistente {slot}")
            refs.extend(step.sources)
        for slot, doc in self.documents.items():
            if doc.step not in step_ids:
                raise ValueError(f"documento {slot}: paso inexistente {doc.step}")
        for ref in refs:
            if ref.code not in self.sources:
                raise ValueError(f"fuente sin catálogo: {ref.code}")
        return self


@lru_cache(maxsize=8)
def load_flow(flow_id: str = DEFAULT_FLOW_ID, version: int = DEFAULT_FLOW_VERSION) -> Flow:
    path = FLOWS_DIR / f"{flow_id}.v{version}.json"
    if not path.is_file():
        raise LookupError(f"{flow_id}@{version}")
    return Flow.model_validate(json.loads(path.read_text(encoding="utf-8")))


def parse_flow_key(key: str) -> tuple[str, int]:
    flow_id, _, version = key.partition("@")
    return flow_id, int(version or DEFAULT_FLOW_VERSION)
