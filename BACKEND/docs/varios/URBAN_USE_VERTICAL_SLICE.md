# Vertical slice: compatibilidad urbanística

## Objetivo

Resolver de forma determinística:

```text
actividad + parcela/SMP + Área de Mixtura + reglas del Cuadro 3.3
```

El resultado es **compatibilidad urbanística preliminar**. No equivale por sí mismo a una habilitación ni reemplaza la verificación normativa oficial.

## Flujo

```text
USIG
  ↓
lat/lon + SMP
  ↓
PostGIS / parcels
  ↓
urban_parcel_rules
  ↓
uso_1 / uso_2 / uso_3
  ↓
activity_use_rules
  ↓
UrbanEvaluationService
  ↓
compatible / conditional / council_review / not_compatible
```

## Cuadro 3.3

`data/reference/cuadro_usos_3_3.json` es un snapshot de referencia. La ingesta crea:

- `activities`;
- `activity_aliases`;
- `activity_use_rules`;
- `source_versions` y `source_resources`.

Ejemplo:

```powershell
python ingestion/ingest_cuadro_usos.py data/reference/cuadro_usos_3_3.json
```

## Código Urbanístico territorial

Primero se ingiere la fuente canónica de parcelas:

```powershell
python ingestion/ingest_parcels.py <parcelas.geojson> --source-version-id <ID_PARCELAS>
```

Después se ingiere el archivo del Código Urbanístico:

```powershell
python ingestion/ingest_codigo_urbanistico.py <codigo_urbanistico.geojson> --source-version-id <ID_CU>
```

La segunda etapa relaciona por SMP ya existente y no reemplaza la geometría de `parcels`.

## Criterio de evaluación

No se infiere que una calle tenga 26 m simplemente porque figure como avenida. Si una regla requiere un ancho mínimo y el dato no está disponible, el resultado queda condicional.

## Evidencia

Las consultas registran evidencia contra:

- `activity_use_rules`;
- `urban_parcel_rules`;
- `procedure_rules`;
- `document_chunks`;
- `source_versions`.

La etapa RAG/IA explica esa evidencia; no sustituye al motor determinístico.
