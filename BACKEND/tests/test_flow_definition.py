"""El flujo declarativo del trámite simulado es consistente con el corpus y con las reglas."""

import json

from app.services.case_flow import load_flow
from app.services.case_rules import RULES
from app.services.sample_kit import KIT_DIR


def test_flow_covers_the_18_corpus_steps_and_every_step_has_sources():
    flow = load_flow()
    covered = sorted({n for step in flow.steps for n in step.corpus_steps})
    assert covered == list(range(1, 19))
    assert all(step.sources for step in flow.steps)
    assert [s.id for s in flow.stages] == ["A", "B", "C"]


def test_every_rule_in_the_flow_is_implemented_and_every_rule_is_used():
    flow = load_flow()
    declared = {r.id for r in flow.rules}
    assert declared == set(RULES)
    used = {rule_id for step in flow.steps for rule_id in step.rules}
    assert used <= declared
    # Toda regla con fuente del catálogo (incluida la "regla del equipo", marcada como no normativa).
    assert all(r.source.code in flow.sources for r in flow.rules)
    assert "no normativa" in flow.sources["EQUIPO"].title


def test_cost_and_notices_follow_fidelity_rules():
    flow = load_flow()
    assert flow.cost.label == "Gratuito" and flow.cost.source.code == "F-05"
    assert "SIMULACIÓN" in flow.simulation_notice and "sin validez oficial" in flow.simulation_notice
    assert "no su autenticidad" in flow.verification_notice
    assert "No subas documentos reales" in flow.documents_notice
    assert "2228" in flow.real_procedure_url


def test_sample_kit_manifest_matches_files_and_slots():
    manifest = json.loads((KIT_DIR / "manifest.json").read_text(encoding="utf-8"))
    flow = load_flow()
    import hashlib

    for item in manifest["items"]:
        data = (KIT_DIR / item["file"]).read_bytes()
        assert hashlib.sha256(data).hexdigest() == item["sha256"]
        assert data.startswith(b"%PDF-") and b"MUESTRA FICTICIA" in data
        assert item["slot"] in flow.documents
        assert set(item["expected_errors"]) <= set(RULES)
