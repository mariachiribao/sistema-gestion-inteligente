# SGI — Contrato de datos y API propuesto para v0.2.0

**Estado:** propuesta para congelar antes de integrar FrontEnd. No reemplaza silenciosamente los endpoints existentes: aplicar adaptadores si hay consumidores.

## 1. Principios

- Un único objeto de contexto integrado: reutilizar `QueryContext` y `QueryResponse` como puente Back–Front.
- `/territory` resuelve territorio; no evalúa actividad ni devuelve trámites.
- `/queries` orquesta la respuesta completa determinista.
- La información ausente se expresa como estado parcial y advertencias; nunca se convierte en “no permitido”.
- Proveniencia por fuente/versionado y metadatos temporales solo cuando existen en origen.
- El DTO público no devuelve el payload original de USIG ni objetos internos de repositorio.
- Todos los resultados publican códigos de estado/advertencias estables, no textos de excepción como contrato.

## 2. Endpoints

| Método y ruta | Uso | Estado recomendado |
|---|---|---|
| `GET /api/v1/health` | Proceso responde. | Mantener. |
| `GET /api/v1/ready` | DB disponible. | Mantener; puede sumar chequeos mínimos versionados. |
| `POST /api/v1/geocoding` | Diagnóstico/geocodificación independiente. | Mantener; DTO público acotado. |
| `POST /api/v1/territory` | Resolver dirección → parcela/territorio. | Implementar como contrato canónico. |
| `GET /api/v1/territory?smp=...` / coords | Consumidores heredados. | Adaptador transitorio `deprecated`; normalizar respuesta o anunciar sunset. |
| `POST /api/v1/territory/evaluate` | Evaluación independiente para tooling/QA. | Mantener y reutilizar el motor, pero no duplicar reglas. |
| `POST /api/v1/queries` | Camino feliz integrado, sin IA para v0.3.0. | Agregador principal para Front. |

No hace falta abrir desde ahora endpoints independientes para mapa, trámites y contexto si el Front puede obtener todo el caso con `/queries`. Añadir un endpoint de procedimientos independiente solo si existe un requisito funcional real para explorar trámites sin una consulta/ubicación.

## 3. Request de `POST /api/v1/territory`

```json
{
  "address": "Av. Corrientes 2500, CABA",
  "include_geometry": true
}
```

`address` obligatorio. `include_geometry` opcional, por defecto `true` para este endpoint. El geocoding debe dar una ubicación o error diferenciado; una ubicación que no se relaciona a una parcela puede devolver `200` con `status=partial` si hay coordenadas.

## 4. Response ilustrativo de `/territory`

Los valores de este ejemplo son estructurales y no afirman el resultado real de la dirección.

```json
{
  "request_id": "<uuid>",
  "status": "resolved",
  "query": {
    "address_input": "Av. Corrientes 2500, CABA",
    "address_normalized": "CORRIENTES AV. 2500"
  },
  "location": {
    "latitude": -34.60,
    "longitude": -58.40,
    "crs": "EPSG:4326"
  },
  "territory": {
    "parcel": {
      "smp": "<SMP_CANONICO_REAL>",
      "partida_ma": null,
      "geometry": null
    },
    "administrative": {
      "barrio": {"id": null, "name": null},
      "comuna": {"id": null, "name": null}
    },
    "urbanism": {
      "status": "available",
      "mixturas": [],
      "special_districts": [],
      "rules": [],
      "source": {"code": "codigo_urbanistico", "version": "<versión cargada>"}
    }
  },
  "resolution": {
    "parcel_match_method": "usig_smp",
    "warnings": []
  },
  "sources": [
    {"code": "usig", "version": null, "retrieved_at": null},
    {"code": "parcelas", "version": "<snapshot real>", "retrieved_at": null},
    {"code": "codigo_urbanistico", "version": "cuadro_3.3_2024-12-31", "retrieved_at": null}
  ]
}
```

### Enumeraciones y reglas

- `status`: `resolved` cuando la parcela canónica se resolvió sin ambigüedad; `partial` cuando hay datos de ubicación pero falta parcela, reglas u otro bloque esencial. Si se necesita diferenciar bloques, hacerlo por `territory.urbanism.status` y `warnings`.
- `urbanism.status`: `available`/`unavailable`; no reinterpretar ausencia de filas como “sin restricciones”.
- `parcel_match_method`: `usig_smp`, `postgis_covers`, `postgis_nearest` solo si hay fallback por proximidad con umbral conocido, u otro valor documentado.
- `geometry`: `Polygon`/`MultiPolygon` GeoJSON de una única parcela y EPSG:4326, o `null` si se pidió omitirla/no está disponible.
- `mixturas`: conservar códigos como códigos. No derivar categorías legales de un código sin un diccionario oficial cargado.
- `special_districts`: lista de códigos agrupados. Una lista vacía en un bloque disponible quiere decir que no hay filas del snapshot cargado; no equipararlo si la fuente o el bloque no están disponibles.
- `warnings`: códigos estables como `PARCEL_NOT_RESOLVED`, `PARCEL_AMBIGUOUS`, `URBAN_RULES_UNAVAILABLE`, `GEOMETRY_OMITTED`, `ADDRESS_PARTIALLY_RESOLVED`.

## 5. Request de `POST /api/v1/queries`

```json
{
  "question": "Quiero abrir una cafetería en Av. Corrientes 2500. ¿Qué tengo que hacer?",
  "activity": "cafetería",
  "address": "Av. Corrientes 2500, CABA",
  "surface_m2": null,
  "street_width_m": null,
  "frontage_m": null,
  "include_geometry": true,
  "retrieve_evidence": false,
  "generate_answer": false
}
```

Para v0.3.0, `activity` es explícita y se normaliza por catálogo/aliases deterministas. No depender de que el backend extraiga de forma general actividad y dirección desde `question`. Si el Front solo dispone de texto libre, el parser será deliberadamente acotado; ambigüedad → error/estado `partial` y aclaración, no una selección silenciosa.

`include_geometry` debe añadirse a `QueryRequest` y transmitirse al servicio territorial. En el camino determinista los flags de IA/evidencia permanecen `false`; idealmente el build de v0.3 ofrece una configuración clara para impedir que un cliente los active accidentalmente.

## 6. Contrato de respuesta integrada

La respuesta integrada conserva el modelo actual y se amplía sin crear otro envoltorio paralelo:

```json
{
  "query_id": "<uuid-o-id-de-consulta>",
  "status": "resolved",
  "answer": null,
  "context": {
    "consulta": {
      "texto_original": "Quiero abrir una cafetería en Av. Corrientes 2500. ¿Qué tengo que hacer?",
      "actividad_original": "cafetería",
      "direccion_original": "Av. Corrientes 2500, CABA"
    },
    "actividad": {
      "id": 123,
      "codigo": "<código real>",
      "nombre": "<nombre canónico real>",
      "estado_mapeo": "alias_approved",
      "source_version_id": 1,
      "alias_source_version_id": 1
    },
    "ubicacion": {
      "direccion_original": "Av. Corrientes 2500, CABA",
      "direccion_normalizada": "<resultado real USIG>",
      "latitud": null,
      "longitud": null,
      "smp": null,
      "advertencias": [],
      "desde_cache": false,
      "source_version_id": null
    },
    "territorio": {
      "parcela": null,
      "reglas_urbanisticas": [],
      "usos_suelo": [],
      "compatibilidad_urbanistica": null
    },
    "procedimientos": [],
    "fuentes": []
  },
  "evidence": [],
  "links": {}
}
```

Los `null`, IDs y listas del ejemplo son marcadores ilustrativos, no datos esperados de esa dirección. Tipos actuales que conviene conservar: `Consulta`, `Actividad`, `Ubicacion`, `Territorio`, `Procedimiento`, `Fuente`, `QueryContext`, `QueryResponse`. Añadir `include_geometry`, advertencias/status de cada subsistema y metadata que la base realmente soporte. La respuesta global debe poder ser `partial` aunque algunos bloques se hayan resuelto bien.

## 7. Errores normalizados

```json
{
  "error": {
    "code": "ADDRESS_NOT_FOUND",
    "message": "No pudimos ubicar esa dirección en CABA.",
    "request_id": "<uuid>"
  }
}
```

| HTTP | Código propuesto | Uso |
|---|---|---|
| 422 | `INVALID_REQUEST` | Campos faltantes, coordenadas incompletas, medidas inválidas. |
| 404 | `ADDRESS_NOT_FOUND` | La fuente respondió pero no resolvió la dirección. |
| 422 | `ADDRESS_OUTSIDE_CABA` | Ubicación resuelta fuera del ámbito del slice. |
| 422 | `ACTIVITY_UNKNOWN` | Actividad sin correspondencia en catálogo/aliases. |
| 409 o 422 (decidir y congelar) | `ACTIVITY_AMBIGUOUS` | Más de un mapeo posible y se necesita aclaración. |
| 503 | `GEOCODING_UNAVAILABLE` | Proveedor externo temporalmente inaccesible. |
| 200 + `status=partial` | `PARCEL_NOT_RESOLVED` en warnings | Ubicación disponible pero parcela no resuelta. |
| 200 + `status=partial` | `URBAN_RULES_UNAVAILABLE` | Parcela disponible, reglas no disponibles. |
| 200 + `status=partial` | `PROCEDURES_UNAVAILABLE` | Contexto territorial sí, datos de procedimiento no. |
| 500 | `INTERNAL_ERROR` | Fallo inesperado; no exponer SQL, stack trace ni payloads internos. |

Los errores `partial` son advertencias por subsistema y no necesariamente errores HTTP. El criterio exacto debe mantenerse uniforme entre `/territory` y `/queries`.

## 8. Proveniencia y actualización

Mínimo útil por fuente: `code`, `name`, `publisher`, `canonical_url`, `version_label`, `status`, `checksum_sha256` (si existe), `published_at`/`effective_from`/`effective_to` (si la fuente los ofrece), `retrieved_at` para el recurso y `source_version_id` para enlaces internos. No confundir `retrieved_at` (la descarga/carga) con publicación o vigencia legal. Para USIG, si no expone versión formal de dataset, registrar proveedor y hora de consulta/cache en la sección de ubicación, sin inventar número de versión.

Cada decisión de evaluación debería enlazar la regla usada con un `source_version_id` y, en la medida que el esquema lo permita, su `raw_value`/condición. El Front necesita poder distinguir: “no permitido según esta regla”, “condicional con dato faltante”, “no hay regla cargada” y “no se pudo resolver parcela”.

## 9. Reglas de consistencia

- Una misma entrada + el mismo conjunto de snapshots produce la misma salida estructurada.
- Toda geometría lleva coordenadas `[longitud, latitud]` y CRS explícito.
- Todas las fechas deben usar ISO 8601 con zona horaria para timestamps.
- Los arrays vacíos solo significan “ningún registro encontrado en el conjunto disponible” si el subsistema se encuentra disponible; si no, expresarlo por estado/warning.
- Los términos normativos no se infieren solo por código si no hay diccionario validado.
- Los resultados observacionales de usos del suelo son contexto, no prueba legal de permiso.
- Los requisitos de trámites deben proceder de una fuente revisada; la lógica de integración no crea pasos administrativos.
