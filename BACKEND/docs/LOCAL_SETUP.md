# Puesta en marcha local — Gestión Inteligente Backend v0.1.0

Esta guía cubre el entorno de desarrollo local y las primeras pruebas. La base PostgreSQL puede ser Cloud SQL mediante Cloud SQL Auth Proxy o una instalación PostgreSQL/PostGIS local.

## 1. Requisitos

- Python 3.12 o 3.13.
- `uv` recomendado, o `venv` + `pip`.
- Acceso a PostgreSQL con PostGIS y pgvector.
- Ollama solo es necesario para embeddings/generación.
- Los datos reales de PDF/CSV/GeoJSON solo son necesarios para ejecutar la ingesta.

## 2. Crear entorno Python

Con `uv`:

```powershell
cd backend
uv venv
.\.venv\Scripts\Activate.ps1
```

Con Python estándar:

```powershell
cd backend
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
```

## 3. Dependencias según la tarea

Solo API + DB:

```powershell
uv sync
```

Desarrollo y tests:

```powershell
uv sync --extra dev
```

Ingesta PDF/GIS:

```powershell
uv sync --extra dev --extra ingest
```

Con `pip`:

```powershell
pip install -e ".[dev]"
pip install -e ".[dev,ingest]"   # solo si se ejecuta la ingesta
```

## 4. Generar lockfile

El repositorio no incluye un `uv.lock` generado en este entorno. En un equipo con acceso a PyPI:

```powershell
uv lock
```

Committear `uv.lock`. A partir de ahí CI debe instalar con el lock congelado.

## 5. Configurar variables

```powershell
Copy-Item .env.example .env
```

Definir como mínimo:

```dotenv
DATABASE_URL=postgresql://gestion_app:CONTRASENA@127.0.0.1:5432/gestion_inteligente
```

Para una primera ejecución se recomiendan `DB_MIN_SIZE=1` y `DB_MAX_SIZE=5`.

## 6. Aplicar migraciones

Desde `backend/`:

```powershell
python scripts/migrate.py
```

La secuencia actual es:

```text
001_initial.sql
      ↓
002_embedding_claims.sql
      ↓
003_provenance_and_audit.sql
      ↓
004_runtime_hardening.sql
```

El runner usa un advisory lock para evitar que dos procesos apliquen migraciones simultáneamente.

No modificar una migración que ya haya sido aplicada en un entorno compartido.

## 7. Verificar la base

```powershell
python scripts/check_db.py
```

## 8. Probar Ollama

```powershell
ollama pull bge-m3
ollama pull qwen3:8b
ollama list
```

La API espera Ollama en `http://127.0.0.1:11434` por defecto.

## 9. Ejecutar la API

```powershell
uvicorn app.main:app --reload
```

Comprobar:

```text
http://127.0.0.1:8000/docs
```

Health:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health
```

Ready:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/ready
```

## 10. Primera prueba funcional

Primero geocodificación:

```powershell
$body = @{ address = "Corrientes 2500" } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/geocoding -ContentType "application/json" -Body $body
```

Después query sin generación, para aislar DB + USIG + territorio + trámites:

```powershell
$body = @{
  question = "Quiero abrir una cafetería en Corrientes 2500. ¿Qué debería verificar?"
  activity = "cafetería"
  address = "Corrientes 2500"
  retrieve_evidence = $false
  generate_answer = $false
} | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/queries -ContentType "application/json" -Body $body
```

Activar retrieval cuando existan documentos cargados:

```powershell
$body = @{
  question = "Quiero abrir una cafetería en Corrientes 2500. ¿Qué debería verificar?"
  activity = "cafetería"
  address = "Corrientes 2500"
  retrieve_evidence = $true
  generate_answer = $false
} | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/queries -ContentType "application/json" -Body $body
```

Finalmente activar generación:

```powershell
$body = @{
  question = "Quiero abrir una cafetería en Corrientes 2500. ¿Qué debería verificar?"
  activity = "cafetería"
  address = "Corrientes 2500"
  retrieve_evidence = $true
  generate_answer = $true
} | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/queries -ContentType "application/json" -Body $body
```

## 11. Limpieza periódica de caché

Para evitar crecimiento indefinido de `geocoding_cache`:

```powershell
python scripts/cleanup_cache.py --batch-size 1000
```

En producción esto debe programarse como tarea de mantenimiento.

## 12. Pruebas automáticas

```powershell
ruff check .
pytest -q
```

Los tests unitarios no requieren acceso a USIG, Ollama ni PostgreSQL.

## 13. Orden recomendado para el vertical slice

```text
1. Crear DB
2. Aplicar migraciones 001 → 004
3. Ejecutar check_db.py
4. Probar /health y /ready
5. Probar /geocoding con Corrientes 2500
6. Cargar documentos PDF
7. Generar embeddings
8. Probar /queries sin RAG
9. Probar /queries con RAG
10. Probar /queries con Ollama
11. Revisar query_runs + query_evidence
```

La interpretación de una frase natural a `activity + address` sigue siendo una etapa posterior: el endpoint actual recibe esos campos explícitos para mantener decisiones críticas deterministas.
