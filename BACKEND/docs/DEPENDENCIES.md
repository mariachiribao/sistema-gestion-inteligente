# Dependencias — v0.1.0

## Runtime obligatorio

| Dependencia | Motivo | ¿Se usa directamente? |
|---|---|---|
| `fastapi` | Framework HTTP y validación de requests | Sí |
| `uvicorn[standard]` | Servidor ASGI usado por el despliegue | Sí |
| `httpx` | Cliente HTTP para USIG y Ollama | Sí |
| `pgvector` | Adaptación de vectores para Psycopg + búsquedas vectoriales | Sí |
| `psycopg[binary,pool]` | PostgreSQL + pool de conexiones | Sí |
| `pydantic` | Modelos y validación de entrada | Sí |
| `pydantic-settings` | Configuración desde `.env`/variables de entorno | Sí |

## Desarrollo

| Dependencia | Motivo |
|---|---|
| `pytest` | Tests unitarios |
| `ruff` | Lint y chequeos estáticos |
| `pip-audit` | Auditoría de vulnerabilidades de dependencias |

## Ingesta offline

| Dependencia | Motivo |
|---|---|
| `PyMuPDF` | Extraer texto de PDFs |
| `geopandas` | Leer/transformar GeoJSON y otras capas vectoriales |
| `pyogrio` | Motor GIS utilizado explícitamente por GeoPandas |

GeoPandas instala `pandas` como dependencia transitiva, por lo que no es necesario declarar `pandas` directamente.

## Dependencias eliminadas

### `fastapi[standard]`

Se reemplazó por `fastapi` + `uvicorn[standard]`. El backend no utiliza actualmente:

- `email-validator`;
- `jinja2`;
- `python-multipart`;
- `fastapi-cli`;
- `fastapi-cloud-cli`;
- `pydantic-extra-types`.

Esto reduce el árbol directo del proyecto sin perder ninguna capacidad utilizada.

### `pandas`

No hay imports directos de `pandas` en el backend. GeoPandas ya lo incorpora transitivamente.

### `pyarrow`

No es necesario. La ingesta GIS dejó de utilizar `use_arrow=True`, evitando una dependencia adicional sin necesidad funcional.

### `analysis`

El extra quedó eliminado porque no contiene dependencias ni código asociado.

## Regla para futuras dependencias

Antes de agregar un paquete nuevo, debe existir una necesidad concreta en el código o en la herramienta de desarrollo. Si una librería solo simplifica unas pocas líneas de una implementación sencilla, mantener la solución nativa mientras no exista un problema medido de mantenibilidad o rendimiento.
