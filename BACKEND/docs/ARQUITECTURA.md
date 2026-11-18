# Arquitectura del backend SGI

Cómo funciona el sistema por dentro: flujo, módulos, modelo de datos, fuentes, reglas de dominio e IA.
Contrato HTTP → [API.md](api/API.md) · Configuración y despliegue → [OPERACION.md](OPERACION.md) · Seguridad → [SEGURIDAD.md](api/SEGURIDAD.md).

---

## 1. Principios

1. **Un solo flujo determinista** resuelve el caso: `POST /api/v1/territory` coordina actividad → ubicación → parcela → normativa → trámite → fuentes. El frontend no encadena llamadas.
2. **La IA nunca es fuente de verdad.** Puede interpretar texto libre (menciones validadas contra el texto) y redactar respuestas sobre datos ya resueltos y fragmentos recuperados **con cita**. No elige actividad, parcela, compatibilidad ni trámite.
3. **Sin evidencia no hay afirmación.** Faltantes se exponen como `partial`, `insufficient_data`, `not_loaded` o advertencias; nunca se convierten en "permitido" o "no permitido".
4. **Trazabilidad por bloque.** Cada dato conserva su `source_version_id`; cada consulta queda auditada en `query_runs` + `query_evidence`.
5. **Conservadurismo territorial.** El SMP manda; no se asigna una parcela por proximidad sin pedir confirmación ni se fabrican polígonos a partir de un punto.
6. **Monolito en capas**, sin microservicios: suficiente para el MVP y fácil de operar en Render Free.

## 2. Flujo principal (`POST /api/v1/territory`)

```text
consulta (actividad + dirección, o texto libre)
  │
  ├─ [opcional] intérprete IA: propone menciones (actividad, dirección, m²) con evidencia literal
  │
  ├─ actividad → catálogo por código / nombre / alias explícito (sin similitud difusa)
  │      └─ ambigüedad o alias provisional → needs_activity_confirmation
  ├─ dirección → USIG (normalización + geocodificación + SMP) con caché en geocoding_cache
  │      └─ sin dirección → needs_address
  ├─ parcela → parcels por SMP (fallbacks en §5.2)
  ├─ territorio → barrio/comuna, mixturas, distritos especiales, usos observados (RUS, opcional)
  ├─ compatibilidad → activity_use_rules × mixturas de la parcela (§5.3)
  ├─ trámite → activity_tramite_mappings (Anexo II, Res. 96/AGC/25) → procedure_variants → requisitos/documentos/pasos
  ├─ fuentes → source_versions de cada bloque
  └─ auditoría → query_runs (+ query_evidence)  →  respuesta con status, warnings, sources, trace
```

Estados de la respuesta: `needs_activity`, `needs_activity_confirmation`, `needs_address`, `partial`, `resolved` (detalle en [API.md](api/API.md#5-estados-del-flujo-de-territory)). `resolved` es orientación informativa, no una autorización legal.

El asistente (`POST /api/v1/assistant`, ver [IA.md](IA.md)) trabaja **después** de este flujo: recibe el `query_run_id`, carga el contexto determinista guardado y responde con fragmentos recuperados y citados del corpus normativo.

## 3. Módulos

```text
app/
├── main.py                 # composición (lifespan), middlewares: request-id, rate limit, headers, CORS
├── __init__.py             # __version__ (única fuente de la versión)
├── api/
│   ├── routes.py           # endpoints v1, validación de entrada, traducción de errores
│   └── sources_helper.py   # recolección de source_version_id por bloque
├── core/
│   ├── config.py           # Settings (pydantic-settings): .env + overlay SGI_ENV_FILE
│   ├── database.py         # pools psycopg (async para la API, sync para scripts) + pgvector
│   ├── rate_limit.py       # ventana deslizante en memoria por IP y grupo de rutas
│   ├── smp.py              # normalización de SMP (sección de 3 dígitos)
│   ├── procedure_codes.py  # crosswalk códigos Anexo II → variantes
│   └── logging.py
├── integrations/
│   ├── usig.py             # cliente USIG (reintentos, semáforo)
│   └── ai/                 # base.py (protocolos), gemini.py, factory.py
├── rag/
│   ├── markdown_chunker.py # corpus Markdown → fuentes (tabla 0) + fragmentos con metadatos
│   ├── prompting.py        # contexto mínimo del caso, consulta de recuperación y prompt
│   ├── citations.py        # validación de [n]/[caso], citas y fuentes deduplicadas
│   └── assistant.py        # AssistantService: recuperar → umbral → generar → validar → auditar
├── repositories/           # SQL: territory, geocoding(+cache), activity, urban_uses,
│                           # activity_tramite_mappings, procedures, sources, queries,
│                           # ai_model, rag (match_document_chunks), assistant
└── services/
    ├── territory_flow.py   # orquestador del flujo principal
    ├── initial_query.py    # extracción determinista de dirección desde texto libre
    ├── input_interpreter.py# intérprete IA (opcional) con validación de evidencia
    ├── geocoding.py        # USIG + caché + single-flight + fallbacks de SMP
    ├── geocoding_result.py # GeocodingResult
    ├── territory.py        # contexto territorial de una parcela
    ├── parcel_geometry.py  # geometría bajo demanda (fuente local opcional)
    ├── urban_uses.py       # parser y evaluador de reglas del Cuadro 3.3
    ├── urban_evaluation.py # compatibilidad actividad × parcela
    └── procedures.py
```

Las rutas no contienen SQL; los repositorios no conocen HTTP; las integraciones no conocen el dominio. Las dependencias se arman una vez en el `lifespan` y viven en `app.state`.

## 4. Modelo de datos (Supabase: PostgreSQL 17 + PostGIS + pgvector)

Esquema definido por `supabase/migrations/` (baseline de producción del 17/11/2026 + incrementales). Extensiones en el esquema `extensions`: `postgis`, `vector`, `unaccent`, `pgcrypto`, `pg_trgm`, `uuid-ossp`.

```text
sources ─< source_versions ─< source_resources ─< documents ─< document_chunks (halfvec(1024), HNSW)
   (cada fila de datos de dominio referencia source_versions.id)

comunas ─< barrios ─< parcels (smp UNIQUE) ─┬─ urban_parcel_rules (mixturas smallint[], indicadores)
                                            ├─< parcel_special_districts
                                            ├── parcel_geometries (polígono 1:1, carga en lote)
                                            └─< land_use_observations (RUS, opcional)
geocoding_cache (respuesta USIG + resolved_parcel_id)

activities ─< activity_aliases                      (alias con source_version_id NULL = definido por el equipo)
activities ─< activity_use_rules (por mixtura)      (Cuadro de Usos 3.3)
activities ─< activity_tramite_mappings             (Res. 96/AGC/25 Anexo II)
procedures ─< procedure_variants / procedure_requirements / procedure_documents / procedure_steps
activity_procedures, procedure_rules                (previstos; hoy vacíos)

query_runs ─< query_evidence                        (auditoría de cada consulta)
ai_models                                           (modelos de embeddings/chat registrados)
```

| Tabla | Filas (prod, 17/11/2026) | Notas |
|---|---:|---|
| parcels | 318.046 | 152 sin regla urbanística |
| urban_parcel_rules | 317.894 | una por parcela |
| parcel_special_districts | 89.574 | |
| activities / activity_use_rules | 325 / 1.300 | 4 mixturas × 325 |
| activity_tramite_mappings | 325 | 293 tipo único, 2 condicionales, 30 sin correspondencia |
| procedures / variants / requisitos / documentos / pasos | 2 / 4 / 19 / 7 / 12 | solo el caso piloto |
| documents / document_chunks | 8 + 13 / 235 | corpus normativo: 12 fuentes oficiales + guía del equipo (en local; producción tras la promoción) |

Seguridad de la base: RLS habilitado en todas las tablas de `public`, sin políticas y **sin privilegios para `anon`/`authenticated`**. El backend se conecta como `postgres` por el pooler en modo sesión. Detalle en [SEGURIDAD.md](api/SEGURIDAD.md).

## 5. Reglas de dominio

### 5.1 Actividad
- Resolución por **código**, **nombre oficial** o **alias catalogado**; nunca por similitud difusa. `GET /activities` solo sugiere.
- Un alias `provisional` (p. ej. "Cafetería" → 1.5) permite una **vista previa** de compatibilidad pero exige confirmación (`needs_activity_confirmation`). Ese alias no tiene `source_version_id`: lo definió el equipo, no una fuente oficial.
- Si llegan `activity` y `activity_code`, deben corresponder al mismo registro (`ACTIVITY_CODE_AND_NAME_CONFLICT` si no).

### 5.2 Ubicación, SMP y parcela
- USIG normaliza la dirección, geocodifica y devuelve el SMP. Las respuestas se cachean (`USIG_CACHE_TTL_HOURS`; resultados parciales con TTL más corto) y las consultas concurrentes a la misma dirección comparten una sola llamada (*single-flight*).
- **Fallback de SMP** (alturas sin puerta oficial: USIG interpola y `/smp` responde `ErrorPuertaInexistente`): 1) `/smp` con la altura pedida; 2) `/smp` con la puerta oficial de `reverse_geocoding.puerta`; 3) `reverse_geocoding.parcela` si tiene formato SMP. La procedencia queda en `usig_raw.smp_resolution`.
- SMP normalizado con sección de 3 dígitos (`009-028-010B`).
- Parcela: 1) SMP exacto; 2) contención inequívoca del punto en un polígono; 3) candidato más cercano a ≤ 35 m que aventaje al segundo por ≥ 4 m → `confirmation_required=true` y estado `partial` (nunca `resolved`). Empates o múltiples polígonos → `PARCEL_MATCH_AMBIGUOUS`.

### 5.3 Compatibilidad urbanística
- Fuente normativa: **Cuadro de Usos 3.3** (`activity_use_rules`) × **mixturas** de la parcela (`urban_parcel_rules.mixturas`). RUS (`land_use_observations`) es contexto observacional y **no** decide compatibilidad.
- Estados: `compatible`, `conditional`, `council_review`, `not_compatible`, `insufficient_data`. Se evalúa cada mixtura; se informa la mejor y se conservan todas las evaluaciones con su `raw_value`.
- Condiciones de superficie, frente o ancho de calle sin dato del usuario → `conditional`/`insufficient_data`; nunca se suponen valores (la superficie del lote no es la del local).
- Distritos especiales presentes degradan un resultado favorable a revisión (no se interpretan automáticamente).
- `mixturas: []` o regla ausente → `URBAN_RULE_NOT_FOUND` / `insufficient_data`, no "sin restricciones".

### 5.4 Trámite (Anexo II) y procedimientos
- La **clasificación** (`activity_tramite_mappings`: `DDRR_CP`, `DDRR_SP`, `LICENCIA`, condicionales o sin correspondencia) es distinta del **procedimiento detallado** (`procedures` + variantes, requisitos, documentos, pasos).
- Crosswalk único en `app/core/procedure_codes.py`: `DDRR_CP → DDRR_CON_PLANO`, `DDRR_SP → DDRR_SIN_PLANO`, `LICENCIA → LICENCIA`. Un código sin variante real (p. ej. `DDRR_E`) no se inventa.
- Mapeos condicionales o sin correspondencia conservan sus alternativas y nunca reciben un tipo por defecto. Detalle no cargado → `PROCEDURE_DETAILS_NOT_LOADED`; incompleto → `PROCEDURE_CONTENT_INCOMPLETE`.

### 5.5 Geometría parcelaria

**Dónde vive el polígono: `parcel_geometries`, una fila por parcela (1:1 con `parcels`).** Se carga una sola vez con `scripts/load_parcel_geometries.py` ([OPERACION §3.3b](OPERACION.md#33b-polígonos-de-parcelas-mapa)). Se eligió esta tabla y no una columna `parcels.geom` por cuatro razones:
- **Ya está integrada:** la resolución por SMP, `/map/parcel/{smp}`, la búsqueda por punto (`ST_Covers` con índice GiST) y la de la parcela más cercana ya la leen. No hace falta migración ni cambio de código.
- **Procedencia propia:** `source_version_id`, `checksum_sha256` y `loaded_at` por fila. El contorno puede actualizarse sin tocar `parcels`, que tiene seis tablas con FK hacia ella.
- **Recarga segura:** un upsert sobre una tabla separada, sin reescribir las 318 mil filas de `parcels` ni engordarla. `parcels` se lee en cada consulta y queda angosta.
- **Columna en `parcels`:** habría que agregarla, migrar el código y borrar `parcel_geometries`. Además, si existieran las dos, el código consultaría ambas (modo `combined`). La única ventaja sería ahorrar un JOIN por clave primaria, que cuesta 0,1 ms.

Con la tabla completa, `/territory` devuelve `geometry_status=cached` y el polígono si se pide `include_geometry: true`. No hace falta archivo ni `requirements-ingestion.txt` en el runtime. Lo siguiente describe la alternativa bajo demanda (un archivo montado y `PARCEL_GEOMETRY_SOURCE_PATH`), que queda solo como respaldo.

- USIG **no** publica polígonos de parcela. La fuente es el dataset oficial *Parcelas* de BA Data, convertido a GeoPackage indexado por `smp` y montado localmente.
- Configuración: `PARCEL_GEOMETRY_SOURCE_PATH`, `PARCEL_GEOMETRY_SOURCE_LAYER`, `PARCEL_GEOMETRY_SOURCE_VERSION_ID` (ID de `source_versions` de `sources.code='parcelas'` que corresponde a ese archivo; obligatorio) y `PARCEL_GEOMETRY_CACHE_ON_RESOLVE`. Requiere `requirements-ingestion.txt`.
- Solo se lee y cachea en `parcel_geometries` el polígono del SMP consultado; nunca se genera un polígono desde un punto. Sin fuente configurada: `geometry_status=source_not_configured` y el mapa usa el marcador.
- En Render no hay archivo (Render Free no tiene disco persistente): se usa la carga en lote.

### 5.6 Fuentes y procedencia
`sources` (qué) → `source_versions` (qué versión, estado `active|ingested|superseded|invalid`, fechas, checksum) → `source_resources` (URL/archivo, fecha de captura). Una sola versión `active` por fuente. Las respuestas listan en `sources` las versiones usadas por cada bloque.

Fuentes integradas en el flujo: USIG, Catastro/Parcelas, Código Urbanístico (mixturas) y Cuadro de Usos 3.3, Res. 96/AGC/25 Anexo II, fichas oficiales de habilitación (GCBA/AGC). Corpus normativo del asistente (`DATA/corpus/corpus_unificado_cafeteria_para_llevar.md`): 12 fuentes oficiales con código visible `F-01…F-16` (`sources.code = corpus_f01…`, `display_code = 'F-01'`), versión según la tabla 0 del corpus y fecha de captura en `source_resources.retrieved_at`. F-01, F-03 y F-05 se vinculan por `related_source_id` con `codigo_urbanistico`, `gcba_resolucion_96_agc_25` y `gcba_habilitacion_expres` para no mostrar la misma norma dos veces. La guía del equipo es `corpus_guia_sgi` (`authority_level = 'contextual'`, **no oficial**).

## 6. IA

Resumen (detalle, operación, riesgos y escalado en **[IA.md](IA.md)**):
- Proveedores intercambiables detrás de `LLMProvider` y `EmbeddingProvider` (`app/integrations/ai/`); hoy, Google Gemini (`gemini-3.5-flash-lite` para chat y extracción, `gemini-embedding-2` de 1024 dimensiones).
- **Intérprete de entrada** (opcional) en `/territory`: menciones con evidencia literal, validadas contra el texto y el catálogo; si falla, la consulta sigue en modo determinista.
- **Asistente** `/assistant`: contexto mínimo del caso + redacción de datos personales + conversación guardada en el servidor → búsqueda híbrida en el corpus (`match_document_chunks`, HNSW + GIN) → umbral de similitud (sin evidencia no se llama al LLM) → tope diario → respuesta con citas `[n]`/`[caso]` validadas en el backend → auditoría como consulta hija.

## 7. Decisiones de diseño vigentes

| Decisión | Motivo |
|---|---|
| Mapa con marcador por coordenadas; polígono propio solo con fuente oficial configurada | TECBA pide ubicación + una capa/información territorial. Ciudad 3D no ofrece un contrato público estable (iframe/deep link/GeoJSON por SMP); no se raspa ni se embebe. IDECABA (WMS/WFS) queda como opción a evaluar con `GetCapabilities`. |
| RUS fuera del alcance del cálculo de compatibilidad | Es observacional; el Cuadro 3.3 es la norma. |
| Alias provisional "Cafetería" con confirmación obligatoria | No figura como rubro canónico; se evita presentarlo como equivalencia normativa. |
| Gemini (plan gratuito) en lugar de Ollama | Render Free no puede alojar un LLM; el plan gratuito exige minimización de datos (ver SEGURIDAD). |
| `gemini-3.5-flash-lite` para el chat; `gemini-3.8-flash` descartado en el plan gratuito | Evaluación del 18/11/2026: flash-lite respondió 30/31 con cita válida (p50 2,1 s); 3.8-flash, 0/6 (504 a los ~28 s y cuota diaria agotada). Se puede activar en la cadena (`GEMINI_CHAT_FALLBACK_MODELS`) si se pasa a un plan pago. |
| Umbral de evidencia por similitud coseno, no por RRF | RRF solo ordena; la similitud separa preguntas dentro y fuera del alcance (0,70–0,88 vs. 0,51–0,69). |
| Embeddings de 1024 dimensiones | Recall@8 de 100 % en la evaluación; no hizo falta pasar a 1536. |
| Rate limiting en memoria | Una sola instancia en Render Free; con réplicas, pasar a Redis. |
| Baseline de migraciones desde producción | El historial previo divergía (ver [AUDITORIA_BD.md](sql/AUDITORIA_BD.md)). |
