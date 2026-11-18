# SGI Backend

API del **Sistema de Gestión Inteligente** (InnovaLab / TECBA): a partir de *qué quiere hacer una persona y dónde* ("Quiero abrir una cafetería en Av. Corrientes 2500"), integra fuentes oficiales de la Ciudad y devuelve una orientación trazable sobre territorio, compatibilidad urbanística y trámites. Incluye un asistente con IA que responde **solo** con fuentes citadas.

Stack: Python 3.12 · FastAPI · Supabase (PostgreSQL + PostGIS + pgvector) · Google Gemini · Render.

## Documentación

| Necesito… | Leer |
|---|---|
| Integrar el frontend: endpoints, request/response, estados, errores | [docs/api/API.md](docs/api/API.md) (+ ejemplos reales y Postman en [docs/api/](docs/api/)) |
| Entender cómo funciona: flujo, módulos, modelo de datos, reglas, IA | [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md) |
| Configurar, correr en local, migrar la base, desplegar, probar | [docs/OPERACION.md](docs/OPERACION.md) |
| IA: intérprete, asistente con RAG, corpus, cuotas, riesgos y cómo escalar | [docs/IA.md](docs/IA.md) |
| Seguridad, privacidad de la IA y checklist antes de abrir al público | [docs/api/SEGURIDAD.md](docs/api/SEGURIDAD.md) |
| Qué está hecho, cumplimiento TECBA y qué falta | [docs/ESTADO.md](docs/ESTADO.md) |
| Historial de versiones | [CHANGELOG.md](CHANGELOG.md) |

Material específico: [docs/COMUNICADO_FRONTEND.md](docs/COMUNICADO_FRONTEND.md) (qué cambiar en el frontend para usar `/assistant`, 18/11/2026) · [docs/RENDER_CONFIGURACION.md](docs/RENDER_CONFIGURACION.md) (configuración del servicio en Render) · [docs/sql/AUDITORIA_BD.md](docs/sql/AUDITORIA_BD.md) (auditoría de la base y reconciliación de migraciones, 17/11/2026) · [docs/sql/diagnostico.sql](docs/sql/diagnostico.sql) (consultas de diagnóstico, solo lectura) · [supabase/migrations_archive/README.md](supabase/migrations_archive/README.md) (migraciones históricas: **no aplicar**).

## Inicio rápido (local)

```powershell
py -3.13 -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt; npm install
Copy-Item .env.example .env          # completar DATABASE_URL y GEMINI_API_KEY
npx supabase start -x gotrue,realtime,storage-api,imgproxy,kong,mailpit,postgrest,postgres-meta,studio,edge-runtime,logflare,vector,supavisor
$env:SGI_ENV_FILE=".env.local"       # apunta a la base local (ver OPERACION §3)
python scripts/run_local.py --port 8000
pytest                               # tests unitarios (sin base ni red)
```

Pasos completos, carga de datos y despliegue: [docs/OPERACION.md](docs/OPERACION.md).

## Estructura

```text
BACKEND/
├── app/                  # código de la API (ver docs/ARQUITECTURA.md §3)
├── scripts/              # utilidades: run_local, check_db, smoke, check_ai, migraciones, datos
├── tests/                # pytest (unitarios + integración con -m integration)
├── supabase/
│   ├── migrations/       # historial vigente (baseline + incrementales) — única vía para cambiar la base
│   ├── migrations_archive/  # historial anterior al 17/11/2026, solo como registro
│   └── config.toml       # Supabase local
├── docs/                 # documentación (tabla de arriba)
├── Dockerfile · render.yaml · .env.example
├── requirements*.txt · pyproject.toml · package.json (CLI de Supabase)
├── README.md · CHANGELOG.md
```

## Reglas del equipo

- Trabajar en la rama `backend`; integrar a `main` por Pull Request revisado (`base: main`, `compare: backend`). Mensajes de commit en español con *Conventional Commits* (`feat:`, `fix:`, `docs:`, `chore:`…).
- Nunca commitear `.env`, claves, volcados de la base ni datasets grandes.
- **Cambios de base solo por migración** en `supabase/migrations/`, probada en Supabase local y aplicada con `npx supabase db push --linked` tras `--dry-run` y respaldo ([OPERACION.md §4](docs/OPERACION.md#4-base-de-datos-y-migraciones)). Nada de SQL a mano en producción.
- Toda llamada a IA pasa por el backend; la IA nunca es fuente de verdad.
- Antes de pushear: `ruff check app scripts tests` y `pytest` (lo mismo corre en CI).
