# Operación: configuración, desarrollo local, base de datos, despliegue y pruebas

Todo lo necesario para correr, probar, migrar y desplegar el backend.
Arquitectura → [ARQUITECTURA.md](ARQUITECTURA.md) · Seguridad → [SEGURIDAD.md](api/SEGURIDAD.md).

---

## 1. Requisitos

- Python 3.12 o 3.13 (la imagen de Docker usa 3.12).
- Docker Desktop, para Supabase local. En Windows conviene ubicar el disco de datos de Docker/WSL fuera de `C:` (*Settings → Resources → Advanced → Disk image location*).
- Node.js, solo para la CLI de Supabase (`npx supabase …`, ya incluida en `package.json`).
- Espacio: ~3 GB de imágenes de Supabase y < 1 GB de datos.

Dependencias Python:

| Archivo | Contenido | Dónde se usa |
|---|---|---|
| `requirements.txt` | FastAPI, uvicorn, httpx, psycopg (+pool), pgvector, pydantic(-settings), google-genai | Runtime (Docker/Render) |
| `requirements-ci.txt` | pytest, pytest-asyncio, ruff | CI y desarrollo |
| `requirements-ingestion.txt` | geopandas, pyogrio, shapely | Geometría parcelaria bajo demanda (opcional) |
| `requirements-dev.txt` | todo lo anterior + httpx2 | Desarrollo local |

## 2. Configuración (variables de entorno)

Se leen de `BACKEND/.env` (nunca en Git) y, si se define `SGI_ENV_FILE`, de ese archivo además, que **sobrescribe** a `.env`. Las variables del proceso tienen prioridad sobre ambos. Plantilla completa y comentada: [`../.env.example`](../.env.example). En Render se cargan desde `render.yaml` (los secretos van como `sync: false`).

| Grupo | Variables (valor por defecto) |
|---|---|
| App | `APP_ENV` (`local`; en Render `production`), `LOG_LEVEL` (`INFO`), `DOCS_ENABLED` (`false`). La versión **no** se configura: sale de `app/__init__.py`. |
| Base de datos | `DATABASE_URL` (obligatoria; pooler de Supabase en **modo sesión, puerto 5432**), `DB_MIN_SIZE` (1), `DB_MAX_SIZE` (5), `DB_TIMEOUT_SECONDS` (5) |
| USIG | `USIG_REST_URL`, `USIG_ROOT_URL`, `USIG_GEOCODER_URL`, `USIG_TIMEOUT_SECONDS` (10), `USIG_MAX_RETRIES` (2), `USIG_MAX_CONCURRENCY` (8), `USIG_CACHE_TTL_HOURS` (24), `USIG_PARTIAL_CACHE_TTL_HOURS` (1) |
| HTTP | `CORS_ORIGINS` (orígenes exactos separados por coma), `ALLOWED_HOSTS` (hostnames de la API; vacío = sin control) |
| Rate limiting | `RATE_LIMIT_ENABLED` (`true`), `RATE_LIMIT_DEFAULT_PER_MINUTE` (120), `RATE_LIMIT_TERRITORY_PER_MINUTE` (30), `RATE_LIMIT_ASSISTANT_PER_MINUTE` (10), `TRUSTED_PROXY_HOPS` (0 en local, **1 en Render**) `FRONTEND_PROXY_SECRET` (secreto compartido con el servidor del frontend, ≥ 32 caracteres: el límite se aplica a la IP real del usuario que informa en `X-SGI-Client-IP`; vacío = desactivado). |
| IA | `AI_PROVIDER` (`none`/`gemini`), `GEMINI_API_KEY` (secreto), `GEMINI_CHAT_MODEL` (`gemini-3.5-flash-lite`), `GEMINI_CHAT_FALLBACK_MODELS` (vacío; lista separada por coma), `GEMINI_CHAT_THINKING_LEVEL` (`low`), `GEMINI_EXTRACT_MODEL` (`gemini-3.5-flash-lite`), `GEMINI_EXTRACT_THINKING_LEVEL` (`minimal`), `AI_TIMEOUT_SECONDS` (30), `AI_CHAT_TIMEOUT_SECONDS` (15, por intento; el último modelo reintenta una vez), `AI_MAX_RETRIES` (2), `AI_CHAT_MAX_CONCURRENCY` (2), `AI_EMBED_MAX_CONCURRENCY` (2), `AI_CHAT_MAX_OUTPUT_TOKENS` (2048) |
| Intérprete IA | `AI_INPUT_INTERPRETER_ENABLED` (`false`), `AI_INPUT_INTERPRETER_TIMEOUT_SECONDS` (12) |
| Embeddings | `EMBEDDING_PROVIDER` (`none`/`gemini`), `EMBEDDING_MODEL` (`gemini-embedding-2`), `EMBEDDING_DIMENSION` (1024, igual a la columna `halfvec(1024)`), `EMBEDDING_QUERY_TASK` (`search result`), `EMBEDDING_BATCH_SIZE` (16), `EMBEDDING_MIN_INTERVAL_SECONDS` (0) |
| RAG / asistente | `RAG_ENABLED` (`false`; `true` solo con el corpus ingerido), `RAG_TOP_K` (8), `RAG_RRF_K` (50), `RAG_MIN_SIMILARITY` (0.68, similitud coseno mínima del mejor fragmento), `RAG_MAX_CHUNK_CHARS` (2500), `RAG_MAX_CONTEXT_CHARS` (12000), `ASSISTANT_MAX_QUESTION_CHARS` (1000), `ASSISTANT_MAX_HISTORY` (10, turnos que el servidor recupera), `ASSISTANT_DAILY_LLM_LIMIT` (200 respuestas del LLM por día; 0 = sin tope). `RAG_TOP_K` no puede superar 10. |
| Territorio | `TERRITORY_LAND_USE_LIMIT` (20), `PARCEL_GEOMETRY_SOURCE_PATH`, `PARCEL_GEOMETRY_SOURCE_LAYER`, `PARCEL_GEOMETRY_SOURCE_VERSION_ID`, `PARCEL_GEOMETRY_CACHE_ON_RESOLVE` (`true`) — ver [ARQUITECTURA §5.5](ARQUITECTURA.md#55-geometría-parcelaria-bajo-demanda) |

| USIG | Si USIG corta HTTPS, el cliente pasa solo a HTTP por 10 minutos (log `USIG HTTPS no disponible`). |
| Expediente simulado (0.6.0) | `CASE_FILES_ENABLED` (`true`), `CASE_FILE_TTL_HOURS` (72), `CASE_FILE_MAX_UPLOAD_BYTES` (4194304), `CASE_FILES_KIT_ONLY` (`true`: solo archivos del kit de muestra; **no** desactivar en Render), `AI_EXTRACTION_TIMEOUT_SECONDS` (30), `RATE_LIMIT_CASE_FILES_PER_MINUTE` (30) |

Variables desconocidas se ignoran (variables viejas como `OLLAMA_*`, `APP_VERSION`, `RAG_*_WEIGHT`, `RAG_MIN_SCORE` o `RAG_CANDIDATE_MULTIPLIER` no tienen efecto: conviene borrarlas).

## 3. Desarrollo local

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
npm install                                   # CLI de Supabase
Copy-Item .env.example .env                    # completar DATABASE_URL (staging) y GEMINI_API_KEY
```

Para trabajar contra la base **local** sin tocar `.env`, crear `.env.local` (ignorado por Git):

```dotenv
APP_ENV=local
DATABASE_URL=postgresql://postgres:postgres@127.0.0.1:54322/postgres
DOCS_ENABLED=true
RAG_ENABLED=false
```

y exportar `SGI_ENV_FILE=.env.local` (`$env:SGI_ENV_FILE=".env.local"` en PowerShell).

### 3.1 Supabase local (solo Postgres)

```powershell
npx supabase start -x gotrue,realtime,storage-api,imgproxy,kong,mailpit,postgrest,postgres-meta,studio,edge-runtime,logflare,vector,supavisor
```

Aplica `supabase/migrations/` y deja Postgres en `127.0.0.1:54322` (usuario y clave `postgres`). Si otro proyecto de Supabase usa esos puertos: `npx supabase stop --project-id <otro>` (conserva sus datos). Para empezar de cero **en local**: `npx supabase db reset --local` y volver a cargar los datos.

### 3.2 Datos de referencia

Se copian de producción con un volcado **fuera del repositorio** (pide la contraseña de la base; se puede exportar `SUPABASE_DB_PASSWORD`):

```powershell
npx supabase db dump --linked --data-only -f F:\SGI_backups\<fecha>\data.sql
```

Cargar solo las tablas de referencia de `public`, sin `query_runs`, `query_evidence` ni `geocoding_cache` (datos de usuarios) y sin los esquemas `auth`/`storage` (filtrado descripto en [AUDITORIA_BD.md §4.3](sql/AUDITORIA_BD.md)):

```powershell
Get-Content F:\SGI_backups\<fecha>\data_local_public.sql -Raw | docker exec -i supabase_db_BACKEND psql -U postgres -d postgres -v ON_ERROR_STOP=1 -q
```

### 3.3 Corpus normativo (asistente)

```powershell
python scripts/ingest_corpus.py --database-url postgresql://postgres:postgres@127.0.0.1:54322/postgres --dry-run       # ver el plan
python scripts/ingest_corpus.py --database-url postgresql://postgres:postgres@127.0.0.1:54322/postgres --sources-only  # fuentes y fragmentos, sin embeddings
python scripts/ingest_corpus.py --database-url postgresql://postgres:postgres@127.0.0.1:54322/postgres                 # + embeddings
```

Lee `DATA/corpus/corpus_unificado_cafeteria_para_llevar.md`; es idempotente (re-embebe solo lo que cambió) y reanudable (guarda por lote). `--database-url` es obligatorio y, si no es local, exige `--confirm-production`. Con el plan gratuito, los 235 fragmentos tardan ~2 min (límite de 100 entradas por minuto; el script espera lo que indica Google). Para actualizar el corpus: editar el archivo en `DATA/corpus/` y volver a correr el script (primero en local).

### 3.3b Polígonos de parcelas (mapa)

1. Descargar a mano el dataset *Parcelas* desde <https://data.buenosaires.gob.ar/dataset/parcelas>. El portal rechaza descargas automáticas. Sirve GeoJSON, SHP o ZIP con SHP, GPKG o CSV con columna WKT. Guardarlo en `DATA/parcelas_catastrales/`, que está en `.gitignore` (son 320 MB).
2. Cargarlo:

```powershell
pip install -r requirements-ingestion.txt
$f = "..\DATA\parcelas_catastrales\parcelas_catastrales.shp"
python scripts/load_parcel_geometries.py --file $f --source-version-id 2 --database-url postgresql://postgres:postgres@127.0.0.1:54322/postgres --dry-run   # ver cobertura y tamaño
python scripts/load_parcel_geometries.py --file $f --source-version-id 2 --database-url postgresql://postgres:postgres@127.0.0.1:54322/postgres
python scripts/load_parcel_geometries.py --file $f --source-version-id 2 --use-env-database-url --confirm-production
```

`--source-version-id 2` se usa porque el SHP del 01/07/2026 es **la misma publicación** que cargó `parcels` (`import-inicial-2026-7-7`): 318.046 filas 1 a 1, misma comuna en todas. Con una publicación nueva, omitirlo y pasar `--published-at`: el script registra una versión `ingested` aparte.

Qué hace el script:
- detecta la columna SMP y reproyecta a EPSG:4326;
- repara las geometrías inválidas;
- simplifica a 5 cm (`--simplify-m`): de 24,3 a 5,6 vértices por parcela en promedio, sin diferencia visible en el mapa;
- redondea a ~1 cm;
- vincula por SMP normalizado y omite los SMP repetidos;
- hace upsert en `parcel_geometries`.

Es idempotente. Medido en local con el dataset completo:
- 318.046/318.046 vinculadas (100 %), en ~95 s;
- **100 MB** de tabla más índice (sin simplificar eran 194 MB);
- búsqueda de parcela por punto: 1,8 ms con el índice GiST.

En producción la base pasa de 141 a ~241 MB de 500. Después, `/territory` con `include_geometry: true` devuelve el polígono real desde PostGIS, sin archivo ni dependencias geoespaciales en Render.

### 3.4 Correr la API

```powershell
python scripts/run_local.py --port 8000        # Windows: fuerza SelectorEventLoop (psycopg async no soporta Proactor)
```

En Linux/macOS también: `uvicorn app.main:app --reload`. Docs interactivas en <http://127.0.0.1:8000/docs> (con `DOCS_ENABLED=true`).

## 4. Base de datos y migraciones

**Regla:** producción se modifica **solo** con migraciones versionadas aplicadas con la CLI. Nadie ejecuta SQL a mano en producción (SQL Editor, `psql`, MCP) ni aplica archivos de `supabase/migrations_archive/` (el antiguo `schema_mvp_final` hace `DROP TABLE … CASCADE`).

| Paso | Comando |
|---|---|
| 1. Crear la migración | `npx supabase migration new <nombre>` (en `BACKEND/`) |
| 2. Aplicarla en local | `npx supabase migration up --local` |
| 3. Verificar en local | `pytest`, `SGI_ENV_FILE=.env.local pytest -m integration`, `python scripts/check_db.py`, smoke (§6) |
| 4. Revisar qué se aplicaría | `npx supabase db push --linked --dry-run` |
| 5. Respaldar producción | `npx supabase db dump --linked -f <ruta fuera del repo>` (+ `--data-only` si la migración toca datos) |
| 6. Aplicar | `npx supabase db push --linked` |
| 7. Verificar | `npx supabase migration list --linked`, Security/Performance Advisors, conteos |

Historial vigente: `20261117120000_baseline_production` (estado de producción al reconciliar el historial) + `20261118100000_security_hardening` + `20261119100000_rag_corpus_hybrid_search`. Ver [AUDITORIA_BD.md](sql/AUDITORIA_BD.md).

Utilidades de diagnóstico: `python scripts/check_db.py` (esquema y capacidades, solo lectura), `python scripts/migrate.py` (preflight de las migraciones locales: versiones duplicadas y sentencias destructivas) y [`sql/diagnostico.sql`](sql/diagnostico.sql) (contenido del flujo, solo lectura).

## 5. Despliegue en Render (staging)

**Plan:** Render Free. Se suspende tras 15 min sin tráfico (el primer request puede tardar ~1 min), el filesystem es efímero (todo el estado vive en Supabase), tiene 750 h/mes y una sola instancia. No es un entorno de producción pública. Railway queda como alternativa (crédito gratuito limitado; mismo Dockerfile).

1. **Precondiciones:** `npx supabase migration list --linked` coincide con el repo; migraciones nuevas aplicadas según §4; `python scripts/check_db.py` en verde contra la base del entorno.
2. **Crear el servicio:** Web Service, runtime Docker, plan Free, rama `backend` (no crear Render Postgres). El repo es un monorepo y el `Dockerfile` está en `BACKEND/`: dejar *Root Directory* vacío y configurar **Dockerfile Path `./BACKEND/Dockerfile`**, **Docker Build Context Directory `BACKEND`** y, en *Build Filters → Included Paths*, **`BACKEND/**`** (así un cambio del frontend no redespliega el backend). Con `./Dockerfile` el build falla con `open Dockerfile: no such file or directory`. `render.yaml` refleja esta configuración.
3. **Variables:** `render.yaml` define las no secretas. Completar en el Dashboard:
   - `DATABASE_URL`: Supabase → Connect → **Session pooler** (5432).
   - `GEMINI_API_KEY`: key de Google AI Studio (sin ella la IA queda apagada y el flujo determinista funciona igual).
   - `ALLOWED_HOSTS`: el Blueprint arranca con `*.onrender.com`; cambiarlo al hostname exacto una vez creado.
   - `CORS_ORIGINS`: agregar el origen exacto del frontend desplegado (con protocolo, sin ruta); no usar `*`.
4. **Validar el deploy:**
   1. `GET /api/v1/health` → 200 con la versión.
   2. `GET /api/v1/ready` → `status: ready`; si `degraded=true`, leer `degraded_capabilities`. Un 503 bloquea el deploy.
   3. `GET /api/v1/activities?search=gastronom%C3%ADa`.
   4. `POST /api/v1/territory` con el caso piloto ([API.md §9](api/API.md#9-casos-de-prueba-de-contrato-qa--frontend)): esperar `resolved` y `trace.persistence_status=stored`.
   5. `python scripts/smoke_territory.py --base-url <API_URL>` con la `DATABASE_URL` del mismo entorno (verifica la fila persistida).
   6. CORS desde el navegador con el origen real del frontend (curl no prueba CORS).
   7. Rate limit: más de 30 solicitudes por minuto a `/territory` desde una IP deben dar `429` solo a esa IP (confirma `TRUSTED_PROXY_HOPS=1`).
   8. Asistente: con el corpus ingerido en esa base (`ingest_corpus.py --use-env-database-url --confirm-production`) y todos los fragmentos con embedding, poner `RAG_ENABLED=true` y probar `POST /api/v1/assistant` con el `trace.query_run_id` del paso 4 (una pregunta en alcance → `ok` con citas; "¿Cuál es la capital de Francia?" → `no_evidence`).

### 5.1 Google Gemini (plan gratuito)

- Cargar `GEMINI_API_KEY` en Render y verificar con `python scripts/check_ai.py`.
- Revisar los límites reales del proyecto en <https://aistudio.google.com/rate-limit> antes de cada demo: las cuotas son **por proyecto y por modelo** y se reinician a la medianoche del Pacífico.
- Cuotas observadas, política ante 429, elección de modelos y riesgos: [IA.md §3–4](IA.md#3-operación).

## 6. Pruebas y QA

| Qué | Comando | Requiere |
|---|---|---|
| Lint | `ruff check app scripts tests` | — |
| Unitarias (las mismas que CI) | `pytest` | nada: sin base ni red (dobles de prueba) |
| Integración | `SGI_ENV_FILE=.env.local pytest -m integration` | Supabase local con datos + red (USIG). Se omiten solas si `DATABASE_URL` no es `localhost`. |
| Smoke contra una API | `python scripts/smoke_territory.py --base-url <url>` | API corriendo + `DATABASE_URL` del mismo entorno |
| IA real | `python scripts/check_ai.py` | `GEMINI_API_KEY` |
| Calidad del asistente | `SGI_ENV_FILE=.env.local python scripts/eval_rag.py --query-run-id <uuid> [--retrieval-only] [--ids q01,o01]` | Corpus ingerido en local, `GEMINI_API_KEY` y el `trace.query_run_id` de un `/territory` local (por ejemplo, 1.5.3 en Corrientes 2500) |

**CI** (`.github/workflows/backend-ci.yml`, en la raíz del repo): ruff + pytest unitario en cada push/PR que toque `BACKEND/**`. No usa secretos ni accede a Supabase.

Cobertura automatizada: contrato HTTP de `/territory`, `/health`, `/ready` y errores (`test_territory_api.py`); rate limiting (`test_rate_limit.py`); proveedor Gemini con cliente falso: reintentos, cadena de modelos, cuota, JSON y embeddings (`test_gemini_provider.py`); intérprete (`test_input_interpreter.py`); RAG: chunker, citas, contexto del caso y `AssistantService` con dobles (`test_rag.py`) y contrato de `/assistant` (`test_assistant_api.py`); SMP y geocodificación (`test_geocoding_*`, `test_smp_resolution.py`, `test_address.py`); configuración (`test_config.py`); integración real: privilegios de la base, `/ready`, caso piloto persistido, alias que requiere confirmación y pregunta fuera de alcance auditada en el asistente (`test_integration_local.py`).

**Evaluación del asistente** (`tests/rag_eval.jsonl`, 38 preguntas: 29 en alcance con la fuente y la sección esperadas, 2 seguimientos y 7 fuera de alcance). `scripts/eval_rag.py` reporta recall@k, % respondidas con cita válida, % que citan la fuente esperada, `no_evidence` correctos, respuestas retenidas, citas inválidas, latencia p50/p95 y distribución de similitud para calibrar `RAG_MIN_SIMILARITY`. Correrla antes de cambiar el prompt, el chunking, el modelo o el umbral. Últimos resultados: [ESTADO.md §3](ESTADO.md#3-calidad-del-asistente-evaluación).

**QA manual pendiente de automatizar** (casos de [API.md §9](api/API.md#9-casos-de-prueba-de-contrato-qa--frontend)): parcela sin regla, mapeo condicional, parcela ambigua, USIG caído, geometría con fuente configurada, actividad desconocida/ambigua y *prompt injection* en el intérprete.

Criterio de release: sin bugs P0/P1, ruff + unitarias + integración en verde, smoke `PASS` contra el entorno desplegado, CORS verificado y `trace.persistence_status=stored`.

## 7. Scripts

| Script | Para qué | Escribe |
|---|---|---|
| `scripts/run_local.py` | Levantar la API en local (compatible con Windows) | — |
| `scripts/check_db.py` | Auditoría de esquema y capacidades | no |
| `scripts/smoke_territory.py` | Prueba de punta a punta contra una API + verificación de la fila de auditoría | no (lee) |
| `scripts/check_ai.py` | Verificar key, modelos y dimensión de embeddings | no |
| `scripts/migrate.py` | Preflight de migraciones locales | no |
| `scripts/cleanup_cache.py` | Borrar caché USIG vencida por lotes (`--batch-size`) | sí |
| `scripts/audit_csv.py` | Auditar un CSV antes de ingerirlo (columnas, nulos, duplicados) | no |
| `scripts/ingest_corpus.py --database-url <url>` | Cargar el corpus normativo y sus embeddings (§3.3) | sí |
| `scripts/eval_rag.py --query-run-id <uuid>` | Evaluar el asistente con `tests/rag_eval.jsonl` (solo base local) | no |
| `scripts/load_parcel_geometries.py --file <archivo> --database-url <url>` | Cargar en lote los polígonos de las parcelas (§3.3b) | sí |
| `scripts/ingest_csv.py rus <csv> --source-version-id N` | Cargar el Relevamiento de Usos del Suelo (opcional) | sí |

Los scripts que escriben se prueban primero contra Supabase local.

## 8. Diagnóstico rápido

| Síntoma | Causa probable |
|---|---|
| La API no arranca | `DATABASE_URL` ausente o inválida (el pool se abre al iniciar). En Windows, usar `scripts/run_local.py`. |
| `/ready` → 503 | Base inaccesible o falta el esquema núcleo (`parcels`, `barrios`, `comunas`, `urban_parcel_rules`). |
| Error de CORS en el navegador | Falta el origen exacto en `CORS_ORIGINS`. |
| 400 "invalid host" | `ALLOWED_HOSTS` no incluye el hostname usado. |
| Primera llamada muy lenta | Arranque en frío de Render Free. |
| `429` para todos a la vez | `TRUSTED_PROXY_HOPS` mal configurado (todas las IP parecen la del proxy), o el frontend llama sin `X-SGI-Proxy-Token`/`X-SGI-Client-IP` (o con un secreto distinto de `FRONTEND_PROXY_SECRET`). |
| IA sin efecto | Falta `GEMINI_API_KEY`: el log muestra `ai_providers llm=none`. |
| Asistente `unavailable` con `ASSISTANT_DISABLED` / `CORPUS_NOT_INGESTED` | `RAG_ENABLED=false`, o el corpus no está ingerido en esa base (no hay modelo de embeddings en `ai_models`). |
| Asistente responde `no_evidence` a preguntas válidas | Revisar `top_similarity` en `query_runs.response_json` y correr `eval_rag.py`; puede ser que el corpus no cubra el tema o que el umbral esté alto. |
| `AI_INPUT_INTERPRETER_UNAVAILABLE` o asistente `unavailable` | Buscar `gemini_call ... code=429` en los logs (cuota) y revisar AI Studio. |
| `trace.persistence_status=stored_partial` | Revisar la advertencia devuelta y el esquema de `query_runs`/`query_evidence`. |
| Sin polígono en el mapa | Primero, que el request lleve `include_geometry: true`. Si `geometry_status=source_not_configured`, faltan los polígonos en `parcel_geometries`: cargarlos con `load_parcel_geometries.py` (§3.3b). |
| Texto con acentos rechazado en pruebas con curl en Windows | Codificación de la consola; usar Postman o Python. |
