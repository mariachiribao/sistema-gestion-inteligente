# Backend — Sistema de Gestión Inteligente v0.1.0

Backend del MVP de Gestión Inteligente para InnovaLab.

## Responsabilidades

1. API HTTP con FastAPI.
2. Geocodificación y datos complementarios mediante USIG.
3. Consulta territorial/procedimental con PostgreSQL + PostGIS.
4. Retrieval híbrido con PostgreSQL + pgvector + búsqueda léxica.
5. Generación opcional con Ollama local.
1. Ingesta separada de PDF, CSV/GIS y embeddings.

La ingesta no corre dentro de una request HTTP.

## Estructura

```text
backend/
├── app/
│   ├── api/            # endpoints + contratos HTTP
│   ├── core/           # configuración + pools DB + logging
│   ├── services/       # casos de uso / orquestación
│   ├── repositories/   # SQL y persistencia
│   ├── integrations/   # USIG + Ollama
│   └── rag/            # chunking + retrieval + generación
├── ingestion/          # procesos offline: PDF/GIS/embeddings
├── db/migrations/      # migraciones versionadas
├── scripts/            # utilidades manuales
└── tests/              # pruebas unitarias
```

No hay una capa `domain/` todavía: el dominio actual no justifica otra abstracción.

## Instalación

Para el runtime únicamente, `uv sync` instala solo las dependencias obligatorias. Para desarrollo y tests agregá `dev`; para ingesta de PDF/GIS agregá `ingest`.

Con `uv`:

```bash
uv sync --extra dev --extra ingest
```

Con `pip`:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev,ingest]"
```

Linux/macOS:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e '.[dev,ingest]'
```

Antes del primer commit desde un equipo con acceso a PyPI, generar y versionar `uv.lock`:

```bash
uv lock
```

## Configuración

Copiar `.env.example` a `.env` y completar `DATABASE_URL`.

Parámetros relevantes para concurrencia:

- `DB_MIN_SIZE` / `DB_MAX_SIZE`: pool de PostgreSQL.
- `USIG_MAX_CONCURRENCY`: máximo de requests simultáneas hacia USIG desde un proceso.
- `OLLAMA_CHAT_MAX_CONCURRENCY`: generación simultánea.
- `OLLAMA_EMBED_MAX_CONCURRENCY`: embeddings simultáneos.
- `RAG_MAX_CONTEXT_CHARS`: límite de contexto enviado al LLM.

## Base de datos

Requisitos: PostgreSQL + PostGIS + pgvector.

Aplicar las migraciones con el runner incluido:

```bash
python scripts/migrate.py
python scripts/check_db.py
```

Las migraciones posteriores deben agregarse como nuevos archivos; no se debe editar una migración ya aplicada.

## Ejecutar

```bash
uvicorn app.main:app --reload
```

Swagger: `http://127.0.0.1:8000/docs`

## Endpoints

```text
GET  /api/v1/health
GET  /api/v1/ready
POST /api/v1/geocoding
GET  /api/v1/territory
POST /api/v1/queries
```

Ejemplo:

```http
POST /api/v1/queries
Content-Type: application/json

{
  "question": "Quiero abrir una cafetería en Corrientes 2500. ¿Qué debería verificar?",
  "activity": "cafetería",
  "address": "Corrientes 2500",
  "retrieve_evidence": true,
  "generate_answer": false
}
```

Se recomienda validar primero el contexto estructurado y el retrieval con `generate_answer=false`; después activar generación.

## Ollama

```bash
ollama pull bge-m3
ollama pull qwen3:8b
```

Mantener Ollama en red interna; no publicar `11434` directamente a Internet.

## Ingesta

PDF:

```bash
python -m ingestion.ingest_pdf archivo.pdf --source-version-id SOURCE_VERSION_ID --document-key resolucion_96_agc_25 --title "Resolución 96/AGC/25"
```

Embeddings:

```bash
python -m ingestion.embed_pending --limit 100 --batch-size 25
```

CSV:

```bash
python scripts/ingest_csv.py rus data/rus.csv --source-version-id SOURCE_VERSION_ID_RUS
python scripts/ingest_csv.py urban data/codigo_urbanistico.csv --source-version-id SOURCE_VERSION_ID_CODIGO
```

Parcelas:

```bash
python -m ingestion.ingest_parcels data/parcelas.geojson --source-version-id SOURCE_VERSION_ID_PARCELAS
```

## Pruebas y calidad

```bash
ruff check .
pytest -q
```

## Principios del flujo de consulta

La implementación sigue el enfoque del MVP: primero se resuelve información estructurada y trazable; el LLM solo explica el contexto validado. RAG es opcional y se recomienda únicamente cuando una fuente textual no estructurada aporte valor adicional.

```text
actividad + dirección
        ↓
actividad catalogada + USIG
        ↓
PostGIS / territorio + trámites
        ↓
QueryContext tipado + source_versions
        ↓
RAG opcional
        ↓
Ollama local (explicación)
        ↓
respuesta + evidencia + fuentes
```

La API no implementa autenticación propia todavía. Antes de publicación pública debe integrarse un proveedor institucional OIDC/OAuth y añadirse rate limiting distribuido si se despliega en varias réplicas.

## Decisiones de rendimiento

- Las rutas son `async def`.
- USIG y Ollama usan clientes HTTP compartidos con keep-alive.
- PostgreSQL usa `AsyncConnectionPool` para el runtime HTTP.
- La DB se usa únicamente durante operaciones cortas; no se mantiene una conexión mientras se espera a USIG/Ollama.
- Las llamadas suplementarias de USIG se paralelizan, pero con semáforo global por proceso.
- El retrieval híbrido genera candidatos vectoriales y léxicos antes de combinarlos.
- La respuesta del LLM recibe un contexto acotado; la API sigue devolviendo evidencia completa para trazabilidad.
- Los embeddings se generan en lote.
- El worker de embeddings usa un claim/lease persistente de 30 minutos, no un `FOR UPDATE` que se libera al cerrar la transacción.

## Contrato de responsabilidades

```text
endpoint       → app/api
orquestación   → app/services
SQL            → app/repositories
API externa    → app/integrations
RAG            → app/rag
archivos/datos → ingestion
automatización → scripts
DB             → db/migrations
```


## Puesta en marcha completa

Guías operativas:

- `docs/LOCAL_SETUP.md`: entorno Python, dependencias, migraciones, caché y primeras pruebas.
- `docs/CLOUD_SQL_SETUP.md`: creación y configuración de Google Cloud SQL + Auth Proxy.
- `TECHNICAL_REVIEW.md`: revisión de arquitectura, comparación con las propuestas y cambios aplicados en 0.1.0.

## Dependencias

Las dependencias de runtime son las estrictamente necesarias para servir la API. `dev` contiene herramientas de calidad/tests y `ingest` contiene procesamiento offline de PDF/GIS. No hay un grupo `analysis` en esta versión: no existe código del backend que lo requiera.

`GeoPandas` sigue arrastrando `pandas` como dependencia transitiva; eso es diferente de declarar `pandas` como dependencia directa del proyecto. `PyArrow` se eliminó porque la ingesta no utiliza `use_arrow=True`.

## Empaquetado

El proyecto define explícitamente el backend de build de setuptools y limita el descubrimiento a `app*` e `ingestion*`. Así, `pip install .` y `pip install -e .` no intentan empaquetar `db/` o `tests/`.




# > TRABAJO DEL ÁREA <

El área **Backend** será responsable del desarrollo de los servicios y lógica necesaria para el funcionamiento del Sistema de Gestión Inteligente.

El trabajo inicial incluye:

* Diseñar e implementar los servicios necesarios para el MVP.
* Procesar las solicitudes realizadas desde el frontend.
* Gestionar la información utilizada por el sistema.
* Implementar las integraciones necesarias con las fuentes de información definidas.
* Proporcionar los servicios que necesite el Frontend.
* Participar en la integración del flujo completo del MVP.

La arquitectura y las tecnologías definitivas del Backend se irán definiendo durante el desarrollo del proyecto.

---

## Trabajo con GitHub desde VS Code

Cada integrante debe trabajar en su **rama**, evitando realizar cambios directamente sobre `main`.

### 1. Actualizar el proyecto

Abrir el proyecto en VS Code y abrir:

**Terminal → New Terminal**

```bash
git checkout main
git pull origin main
```

### 2. Ir a la rama de Backend

```bash
git checkout backend
```

Si la rama todavía no existe:

```bash
git checkout -b backend
git push -u origin backend
```

### 3. Realizar el trabajo

Modificar o agregar los archivos correspondientes al área Backend.

### 4. Revisar los cambios

```bash
git status
```

### 5. Guardar los cambios

```bash
git add .
git commit -m "Descripción breve del cambio"
```

Ejemplo:

```bash
git commit -m "Agrega servicio inicial del MVP"
```

### 6. Subir los cambios

```bash
git push origin backend
```

### 7. Crear Pull Request

Desde GitHub:

**Pull requests → New pull request**

Seleccionar:

```text
base: main
compare: backend
```

Agregar una breve descripción de los cambios y crear el Pull Request.

### 8. Integración

El cambio será revisado por el equipo y, una vez aprobado, se integrará a `main`.

**No realizar Push directamente sobre `main`.**


