"""El contrato estructurado no depende de campos libres para su forma principal."""

from app.api.query_context import Actividad, Consulta, QueryContext


def test_query_context_defaults_and_serializes():
    context = QueryContext(
        consulta=Consulta(texto_original="consulta", actividad_original="cafeteria"),
        actividad=Actividad(nombre="Alimentación en general y gastronomía"),
    )
    payload = context.model_dump()
    assert payload["territorio"] == {
        "parcela": None,
        "reglas_urbanisticas": [],
        "usos_suelo": [],
        "compatibilidad_urbanistica": None,
    }
    assert payload["fuentes"] == []


def test_procedure_contract_accepts_normalized_spanish_fields():
    from app.api.query_context import Procedimiento

    procedure = Procedimiento(
        id=1,
        codigo="DDRR_C_P",
        nombre="Declaración Responsable Con Plano",
        requisitos=[{"title": "requisito"}],
        documentos=[{"title": "documento"}],
        pasos=[{"order": 1, "title": "paso"}],
        reglas=[{"rule_type": "eligibility"}],
    )
    assert procedure.model_dump()["requisitos"][0]["title"] == "requisito"
    assert procedure.model_dump()["pasos"][0]["order"] == 1
