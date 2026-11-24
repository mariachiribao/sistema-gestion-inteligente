# Render: configurar el servicio `sistema-gestion-inteligente` (backend v0.4.1)

**Para:** quien administra el servicio `https://sistema-gestion-inteligente.onrender.com` · **Fecha:** 18/11/2026 · **Tiempo:** ~15 min

## Situación

- **Este es el servicio que usa el frontend** (`BACKEND_URL`). Hoy sigue sirviendo la **versión 0.3.7**: `/api/v1/assistant` responde 404.
- Los últimos deploys fallan con:
  ```text
  error: failed to solve: failed to read dockerfile: open Dockerfile: no such file or directory
  ```
  El repo es un monorepo: el `Dockerfile` está en `BACKEND/`, no en la raíz.
- Para probar, se creó otro servicio, `sgi-backend-8lhj.onrender.com`, que ya corre la 0.4.1 con la configuración correcta. **Cuando este quede funcionando, ese otro se elimina** (§5): dos servicios en el plan gratuito comparten las 750 h/mes y confunden.

## 1. Build & Deploy

*Dashboard → servicio → Settings → Build & Deploy*:

| Campo | Valor |
|---|---|
| Branch | `backend` |
| Root Directory | *(vacío)* |
| **Dockerfile Path** | `./BACKEND/Dockerfile` |
| **Docker Build Context Directory** | `BACKEND` |
| **Build Filters → Included Paths** | `BACKEND/**` (así un cambio del frontend no redespliega el backend) |
| Docker Command | *(vacío: usa el `CMD` del Dockerfile)* |
| Pre-Deploy Command | *(vacío: las migraciones **no** se corren desde Render)* |
| Auto-Deploy | On Commit |
| Health Check Path (*Settings → Health Checks*) | `/api/v1/ready` |

Referencia versionada de esta misma configuración: `BACKEND/render.yaml`.

## 2. Variables de entorno

Los polígonos de parcela están en la base: **no** hacen falta `PARCEL_GEOMETRY_SOURCE_PATH` ni las demás `PARCEL_GEOMETRY_*` (si existen, dejarlas vacías).

*Settings → Environment*. Copiar las del servicio nuevo (`sgi-backend-8lhj`) o cargar esta tabla.

### Secretas (cargarlas a mano; nunca en el repo ni en el chat)

| Variable | Valor |
|---|---|
| `DATABASE_URL` | Supabase → *Connect* → **Session pooler** (puerto **5432**). No usar la conexión directa (IPv6) ni el Transaction pooler (6543). |
| `GEMINI_API_KEY` | Key de Google AI Studio del proyecto (pedirla a Manuel; es la misma del servicio nuevo). |
| `FRONTEND_PROXY_SECRET` | Secreto compartido con el frontend (≥ 32 caracteres). Generarlo con `python -c "import secrets; print(secrets.token_urlsafe(32))"` y pasárselo a Frontend por un canal privado: lo cargan con el **mismo valor** en Cloudflare. Sin él, todos los usuarios comparten el límite de 10 preguntas/min. |

### No secretas

| Variable | Valor |
|---|---|
| `APP_ENV` | `production` |
| `LOG_LEVEL` | `INFO` |
| `DOCS_ENABLED` | `false` |
| `AI_PROVIDER` | `gemini` |
| `GEMINI_CHAT_MODEL` | `gemini-3.5-flash-lite` |
| `GEMINI_CHAT_FALLBACK_MODELS` | *(vacío)* |
| `GEMINI_EXTRACT_MODEL` | `gemini-3.5-flash-lite` |
| `AI_CHAT_TIMEOUT_SECONDS` | `15` |
| `AI_INPUT_INTERPRETER_ENABLED` | `false` |
| `AI_INPUT_INTERPRETER_TIMEOUT_SECONDS` | `12` |
| `EMBEDDING_PROVIDER` | `gemini` |
| `EMBEDDING_MODEL` | `gemini-embedding-2` |
| `EMBEDDING_DIMENSION` | `1024` (**debe** coincidir con el corpus cargado en la base) |
| `RAG_ENABLED` | `true` |
| `ASSISTANT_DAILY_LLM_LIMIT` | `200` |
| `DB_MIN_SIZE` / `DB_MAX_SIZE` / `DB_TIMEOUT_SECONDS` | `1` / `5` / `5` |
| `USIG_TIMEOUT_SECONDS` / `USIG_MAX_RETRIES` | `10` / `2` |
| `ALLOWED_HOSTS` | `sistema-gestion-inteligente.onrender.com` |
| `CORS_ORIGINS` | `http://localhost:3000,http://localhost:5173` (el frontend llama desde el servidor, así que CORS no lo afecta) |
| `RATE_LIMIT_ENABLED` | `true` |
| `RATE_LIMIT_DEFAULT_PER_MINUTE` / `_TERRITORY_` / `_ASSISTANT_` | `120` / `30` / `10` |
| `TRUSTED_PROXY_HOPS` | `1` |

### Borrar si existen (de versiones anteriores; ya no se usan)

`OLLAMA_*`, `GROQ_*`, `RAG_VECTOR_WEIGHT`, `RAG_LEXICAL_WEIGHT`, `RAG_CANDIDATE_MULTIPLIER`, `RAG_MIN_SCORE`, `APP_VERSION` (la versión sale del código), `APP_NAME`, `MAX_REQUEST_CHARS`, `QUERY_MAX_CONCURRENCY`, `LEGACY_QUERIES_ENABLED`, `POSTGRES_*`, `SUPABASE_*`. El backend las ignora, pero confunden.

## 3. Desplegar

*Manual Deploy → Deploy latest commit*. En los logs tiene que aparecer:

```text
==> Checking out commit … in branch backend
…
INFO app.integrations.ai.factory ai_providers llm=gemini embeddings=gemini
INFO:     Application startup complete.
==> Your service is live 🎉
```

Si en cambio aparece `GEMINI_API_KEY no está definida: IA deshabilitada`, falta la key: el flujo territorial funciona igual, pero `/assistant` responde `unavailable`.

## 4. Verificar (2 min)

```bash
B=https://sistema-gestion-inteligente.onrender.com/api/v1

curl -s $B/health
# {"status":"ok","version":"0.4.1"}

curl -s $B/ready
# {"status":"ready","degraded":false,"degraded_capabilities":[]}
# Si aparece "assistant_corpus": la base no tiene el corpus (avisar a Backend).

curl -s -X POST $B/territory -H "Content-Type: application/json" \
  -d '{"activity_code":"1.5.3","activity":"Alimentación en general para llevar","address":"Corrientes 2500","surface_m2":40}'
# "status":"resolved" … copiar "query_run_id" de "trace"

curl -s -X POST $B/territory -H "Content-Type: application/json"   -d '{"activity_code":"1.5.3","address":"Corrientes 2500","include_geometry":true}' | grep -o '"geometry_status":"[a-z_]*"'
# "geometry_status":"cached"  (polígono real de la parcela; no requiere variables nuevas)

curl -s -X POST $B/assistant -H "Content-Type: application/json" \
  -d '{"query_run_id":"<el id anterior>","question":"¿Qué trámite tengo que hacer y dónde lo inicio?"}'
# "status":"ok", con citas [caso] y F-05 (tarda ~8 s)
```

La primera llamada después de 15 min sin tráfico tarda ~1 min (Render Free suspende el servicio).

## 5. Cerrar

1. Con §4 en verde, avisar a Frontend y QA que el backend 0.4.1 está activo en la URL de siempre.
2. **Eliminar el servicio de prueba `sgi-backend-8lhj`** (*Settings → Delete Web Service*). No toca la base de datos.

## Qué NO hacer

- **No poner migraciones en el Pre-Deploy Command** ni correr SQL a mano en Supabase: los cambios de esquema los aplica Backend con `npx supabase db push`, después de un respaldo ([OPERACION.md §4](OPERACION.md)).
- No crear una base de datos en Render: la base es Supabase.
- No subir el plan ni agregar instancias sin avisar: el límite por minuto vive en memoria y supone una sola instancia.

Problemas frecuentes:

| Síntoma | Causa | Solución |
|---|---|---|
| `open Dockerfile: no such file or directory` | Dockerfile Path en `./Dockerfile` | §1 |
| `Syntax error - can't find = in "\\"` | Commit anterior a `50bb497` (Dockerfile viejo) | Desplegar el último commit de `backend` |
| `/ready` → `503` o `degraded` | `DATABASE_URL` mal (directa o puerto 6543) | Session pooler, 5432 |
| `/assistant` → `unavailable` `AI_PROVIDER_UNAVAILABLE` | Falta o es inválida `GEMINI_API_KEY` | Cargarla y redesplegar |
| `400 Invalid host header` | `ALLOWED_HOSTS` no incluye el dominio | Poner el hostname exacto |
