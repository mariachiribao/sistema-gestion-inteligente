# Changelog — SGI Backend

Formato: una sección por versión, de la más reciente a la más antigua. Estado actual y pendientes → [docs/ESTADO.md](docs/ESTADO.md).

## 0.4.0 — en curso (noviembre 2026)

**Base de datos**
- Historial de migraciones reconciliado con producción: baseline `20261117120000_baseline_production` generado desde producción, migraciones previas archivadas en `supabase/migrations_archive/` y `migration repair` en producción. Detalle en [docs/AUDITORIA_BD.md](docs/AUDITORIA_BD.md).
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

**Calidad y operación**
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
