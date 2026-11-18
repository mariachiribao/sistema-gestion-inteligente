# Changelog — SGI Backend

Formato: una sección por versión, de la más reciente a la más antigua. Estado actual y pendientes → [docs/ESTADO.md](docs/ESTADO.md).

## 0.4.0 — 18/11/2026

**Base de datos**
- Historial de migraciones reconciliado con producción: baseline `20261117120000_baseline_production` generado desde producción, migraciones previas archivadas en `supabase/migrations_archive/` y `migration repair` en producción. Detalle en [docs/sql/AUDITORIA_BD.md](docs/sql/AUDITORIA_BD.md).
- `20261118100000_security_hardening` (aplicada en producción): sin privilegios para `anon`/`authenticated` en `public`, RLS asegurado e índices de FK para auditoría y RAG.
- Supabase local en Docker como entorno de pruebas; overlay `SGI_ENV_FILE=.env.local`.

**API**
- Rate limiting por IP y grupo de rutas (`429` + `Retry-After`, CORS también en el 429).
- `/ready` sin detalles del esquema en producción; versión única `0.4.0` en `app/__init__.py`.
- `POST /api/v1/queries` retirado (`410 ENDPOINT_RETIRED`); mensajes específicos para códigos de error que caían en el genérico.

**IA**
- Google Gemini detrás de interfaces `LLMProvider`/`EmbeddingProvider` (`app/integrations/ai/`), con timeouts, backoff, semáforos, logs sin contenido y salida JSON validada.
- Cadena de modelos de chat configurable; 429 (cuota) sin reintentos en el mismo modelo; auditoría de modelo, latencia, tokens e intentos.
- Modelo por defecto `gemini-3.5-flash-lite`; embeddings `gemini-embedding-2` (1024).
- Intérprete de entrada migrado a Gemini. Se retiran Ollama, `QueryService` y el RAG heredado.

**Asistente con RAG**
- `POST /api/v1/assistant`: preguntas de seguimiento sobre una consulta de `/territory`, respondidas solo con el contexto del caso y fragmentos del corpus normativo, con citas `[n]`/`[caso]` validadas en el backend. Estados `ok`, `no_evidence` (sin llamar al LLM), `unsupported` y `unavailable`.
- Migración `20261119100000_rag_corpus_hybrid_search`: `match_document_chunks` (vector + texto completo sin acentos, RRF), `fts`, `metadata` y `content_hash` en fragmentos, `sources.display_code`/`related_source_id` y `query_runs.parent_query_run_id`.
- Corpus en `DATA/corpus/` (12 fuentes oficiales + guía del equipo, 235 fragmentos); `scripts/ingest_corpus.py` idempotente y reanudable.
- Umbral de evidencia por similitud coseno (`RAG_MIN_SIMILARITY = 0.68`, reemplaza a `RAG_MIN_SCORE`), calibrado con la evaluación.
- Evaluación: `tests/rag_eval.jsonl` (38 preguntas) + `scripts/eval_rag.py`. Con flash-lite: recall@8 100 %, 30/31 respuestas con cita válida, 7/7 fuera de alcance como `no_evidence`.
- IA: un 429 de embeddings espera el `retryDelay` indicado por Google; en el chat un 429 nunca se reintenta, y un timeout o 5xx pasa al siguiente modelo o, en el último, se reintenta una sola vez (timeout de 15 s; peor caso 30 s).
- Búsqueda: `match_document_chunks` usa los índices HNSW y GIN (antes, un CTE materializado recorría la tabla); verificado con 20.000 vectores (1,7 ms).
- Protecciones: conversación guardada en el servidor (el historial del cliente se ignora), redacción de datos personales (DNI, CUIT, teléfonos, correos) antes de la IA y de la base, tope diario de respuestas del LLM (`ASSISTANT_DAILY_LLM_LIMIT`), `/ready` informa `assistant_corpus`, la ingesta borra fragmentos de versiones reemplazadas y `RAG_TOP_K` ≤ 10.
- `Dockerfile`: las líneas `ENV` terminaban en `\\` y la imagen no compilaba; se adopta la versión corregida en `main`.
- Caché de geocodificación: guarda el punto PostGIS en `geom` (columna e índice GiST agregados en `main` el 21/10, sin uso hasta ahora).
- Código sin uso eliminado: flujo de auditoría de `/queries` en `QueryRepository`, `parse_use_rule`, `canonical_variant_code` y un método duplicado de `TerritoryFlowService`.
- Rate limiting por usuario detrás del frontend: con `FRONTEND_PROXY_SECRET`, el servidor del frontend informa la IP real en `X-SGI-Client-IP` (sin el secreto, el encabezado se ignora).
- Docs: `COMUNICADO_FRONTEND.md` (migración del chat a `/assistant`) y `RENDER_CONFIGURACION.md`.
- `docs/IA.md`: guía de la capa de IA (funcionamiento, operación, riesgos manejados y pendientes, escalado); `docs/sql/diagnostico.sql` sección D para monitorear el asistente y recalibrar el umbral.

**Calidad y operación**
- CI: el fixture de tests ya no depende de detalles internos de FastAPI/Starlette (fallaba con FastAPI 0.163).
- Tests recuperados y nuevos (contrato HTTP, rate limit, proveedor, intérprete, integración contra Supabase local); `pyproject.toml` (ruff + pytest); workflow de CI.
- `.env.example` nuevo; `render.yaml` actualizado; `docker-compose.yml` eliminado; `.dockerignore` excluye `node_modules`, tests y docs.
- Documentación reorganizada en `README.md` + 5 documentos en `docs/`.

## 0.3.5 — 14/10/2026
- Contrato simple para el frontend y guía de despliegue en Render Free (RAG y Swagger desactivados).
- Dependencias GIS separadas del runtime.
- Escritura de evidencia compatible con esquemas de auditoría antiguos (`reference_key`).

## 0.3.4 — 13/10/2026
- Alias provisional "Cafetería" → actividad 1.5 con confirmación obligatoria.
- Crosswalk de códigos Anexo II → variantes de trámite (`app/core/procedure_codes.py`), sin depender de `activity_procedures`.
- Geometría parcelaria bajo demanda desde una fuente local, con procedencia y `geometry_status`; nunca polígonos sintéticos.
- Advertencias de RUS diferenciadas (tabla ausente, dataset vacío, sin observaciones).

## 0.3.3 — 13/10/2026
- Actividad y dirección se resuelven por separado: una actividad desconocida no impide recuperar el contexto territorial.
- Fallback de SMP para alturas sin puerta oficial (puerta oficial de *reverse geocoding* y luego parcela).

## 0.3.2 — 13/10/2026
- Entrada flexible para `/territory` (alias de campos, opcionales vacíos ignorados).
- `/ready` distingue esquema núcleo de capacidades opcionales; 404 (dirección) vs 502 (proveedor).
- Un fallo de auditoría ya no convierte una resolución calculada en 503.

## 0.3.1 — 13/10/2026
- Validación HTTP endurecida, ejemplos OpenAPI, 422 con pistas por campo sin devolver el valor ingresado; Swagger deshabilitado por defecto.

## 0.3.0 — 13/10/2026
- Primer *vertical slice* determinista de punta a punta: catálogo → USIG → SMP/parcela → normativa → compatibilidad → Anexo II → fuentes → auditoría.

## 0.2.0 — 09/10/2026
- Consolidación de la estructura del backend, fuentes, modelos y acceso a datos territoriales.
