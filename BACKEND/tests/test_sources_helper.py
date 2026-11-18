from app.api.sources_helper import procedure_source_ids, territory_source_ids


def test_territory_source_ids_collects_every_block_and_ignores_missing():
    data = {
        "parcel": {"source_version_id": 2, "geometry_source_version_id": None},
        "urban_rules": [{"source_version_id": 1, "special_districts": [{"source_version_id": 7}, {}]}],
        "land_use": [{"source_version_id": 4}, {"source_version_id": None}],
    }
    assert territory_source_ids(data) == {1, 2, 4, 7}
    assert territory_source_ids({}) == set()


def test_procedure_source_ids_collects_mapping_procedure_and_children():
    mapping = {"source_version_id": 16}
    procedures = [{
        "source_version_id": 5,
        "procedure_source_version_id": 7,
        "requisitos": [{"source_version_id": 5}],
        "pasos": [{"source_version_id": 8}],
        "variantes": None,
    }]
    assert procedure_source_ids(mapping, procedures) == {5, 7, 8, 16}
