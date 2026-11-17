# API v1 — contrato para el frontend

**Versión del backend:** 0.4.0 · **Contrato de `/territory`:** `contract_version: "1.2"` · **Base URL:** la URL HTTPS de Render (nunca `localhost` en el código del frontend).

Ejemplos reales (capturados del backend contra Supabase local el 17/11/2026) en [`api/`](api/): respuesta `resolved`, respuesta `needs_activity_confirmation`, error `422` y colección Postman (`sgi.postman_collection.json`, variable `baseUrl`).
Cómo funciona por dentro → [ARQUITECTURA.md](ARQUITECTURA.md).

---

## 1. Camino feliz

1. (Opcional) `GET /api/v1/activities?search=...` para autocompletar el rubro desde el catálogo oficial.
2. `POST /api/v1/territory` con actividad + dirección (o texto libre). **Una sola llamada** resuelve todo el caso.
3. Mostrar el resultado según `status`, `warnings` y `trace`; conservar `request_id` y `trace.query_run_id`.
4. Mapa: marcador con `location.latitude/longitude`. Polígono solo si llega una geometría real (`GET /api/v1/map/parcel/{smp}`).
5. Preguntas de seguimiento: `POST /api/v1/assistant` con el `trace.query_run_id` (en construcción, ver [ESTADO.md](ESTADO.md)).

No encadenar geocoding → parcela → normativa → trámite: lo hace el backend.

Variables del frontend: `NEXT_PUBLIC_SGI_API_BASE_URL` (Next.js) o `VITE_SGI_API_BASE_URL` (Vite), sin `/` final. Nunca poner en variables públicas `DATABASE_URL`, claves de Supabase ni API keys de IA. Toda llamada a IA pasa por el backend.

## 2. Endpoints

| Método | Ruta | Uso | Límite/min por IP |
|---|---|---|---:|
| `GET` | `/api/v1/health` | Liveness (`{"status":"ok","version":"0.4.0"}`) | exento |
| `GET` | `/api/v1/ready` | Readiness de base y esquema: `status`, `degraded`, `degraded_capabilities` (`schema_capabilities` solo fuera de producción) | exento |
| `GET` | `/api/v1/activities?search=&limit=20&offset=0` | Catálogo/autocompletado (`limit` 1–100) | 120 |
| `POST` | `/api/v1/territory` | **Consulta integrada principal** | 30 |
| `GET` | `/api/v1/map/parcel/{smp}` | Feature GeoJSON de la parcela (`geometry: null` + `status: partial` si no hay polígono) | 120 |
| `GET` | `/api/v1/context/parcel/{smp}` | Contexto territorial por SMP (recargar el panel sin geocodificar) | 120 |
| `GET` | `/api/v1/activities/{activity_id}/procedures` | Clasificación Anexo II y detalle de trámites de un rubro | 120 |
| `POST` | `/api/v1/assistant` | Asistente con fuentes citadas (Fase 4) | 10 |

Compatibilidad, no usar en el frontend nuevo (`deprecated`): `POST /api/v1/geocoding`, `GET /api/v1/territory?smp=|latitude=&longitude=`, `POST /api/v1/territory/evaluate`. **Retirado:** `POST /api/v1/queries` → `410 ENDPOINT_RETIRED`.

## 3. `POST /api/v1/territory`

### Request

```json
{
  "activity": "Alimentación en general y gastronomía",
  "activity_code": "1.5",
  "address": "Corrientes 2500",
  "surface_m2": 80,
  "include_geometry": false,
  "confirm_activity": false
}
```

| Campo | Tipo | Req. | Descripción |
|---|---|---|---|
| `activity` | string ≤ 200 | camino feliz | Nombre elegido del catálogo (o texto del usuario). Alias: `actividad`, `rubro`, `commercial_activity`. |
| `activity_code` | string ≤ 40 | no | Código del catálogo. Si va con `activity`, deben ser el mismo registro. Alias: `codigo_actividad`, `activityCode`. |
| `address` | string ≤ 250 | camino feliz | Dirección en CABA. Alias: `direccion`, `domicilio`, `commercial_address`. |
| `query` | string ≤ 4000 | no | Texto libre ("Quiero abrir una cafetería en Corrientes 2500"). Alias: `consulta`, `question`. Los campos explícitos tienen prioridad. |
| `surface_m2`, `street_width_m`, `frontage_m` | número > 0 | no | Datos del local. No estimarlos en el frontend. `""` se trata como no informado. |
| `include_geometry` | bool | no (`false`) | Pide el polígono si hay fuente configurada. |
| `confirm_activity` | bool | no (`false`) | Confirma una actividad sugerida/provisional. También se puede reenviar con el nombre y código elegidos. |

Al menos uno de `activity`, `activity_code`, `address` o `query`; si no, `422 INPUT_REQUIRED`. Los campos desconocidos se ignoran, pero conviene enviar solo los documentados.

### Response (estructura; ver ejemplos completos en `api/`)

| Bloque | Contenido |
|---|---|
| `contract_version`, `request_id`, `generated_at`, `status` | Versión del contrato, ID de la solicitud, fecha y **estado funcional** (§4). |
| `query` | Entradas recibidas, dirección usada y método (`explicit_input`, `deterministic_pattern`, `ai_interpreter_candidate`, `not_found`), `input_interpretation`, `parameters` (incluye `extracted_by_ai`). |
| `execution` | `mode: "deterministic"`, `ai_used`, `ai_stages.input_interpreter` (`enabled`, `status`, `called`, `used`, `candidate_count`, `fallback`). |
| `activity` | Registro del catálogo, `resolution_method`, `confirmation_required`, `confirmation_status`, candidatos cuando hay ambigüedad. |
| `location` | Dirección normalizada, `latitude`/`longitude` (EPSG:4326), `smp`, `usig_map_url`, `from_cache`. |
| `territory` | `parcel` (id, smp, `match_method`, `geometry`, `geometry_status`), `administrative` (barrio, comuna), `urbanism` (`status`, `mixturas`, `special_districts`, `indicators`), `land_use`, `useful_data`, `adjacent_streets`. |
| `compatibility` | `status` (`compatible`, `conditional`, `council_review`, `not_compatible`, `insufficient_data`), `evaluations` por mixtura con `raw_value`, `notes`, `inputs`, `basis`, `activity_confirmation_required`. |
| `procedure_type_mapping` | Clasificación Anexo II: `procedure_type_code`/`label`, `status` (`confirmed`, condicional, sin correspondencia), página y fuente. |
| `procedures` | `status` (`available`, `partial`, `not_loaded`) e `items` con `requisitos`, `documentos`, `pasos`, `variantes` (cada uno con `conditional` y `source_version_id`). |
| `sources` | Versiones de fuente usadas: `code`, `name`, `publisher`, `version`, `status`, `url`, `published_at`, `checksum_sha256`. |
| `warnings` | Códigos de máquina (§5). |
| `next_action` | Texto con el siguiente paso cuando falta algo (confirmación, dirección). |
| `metadata`, `trace` | `ai_used`, `source_count`; `trace.query_run_id` (usar para `/assistant`), `trace.persistence_status` (`stored`, `stored_partial`, `unavailable`). |

## 4. Estados del flujo

| `status` | Qué mostrar |
|---|---|
| `needs_activity` | Pedir que elija un rubro del catálogo. |
| `needs_activity_confirmation` | Mostrar el rubro sugerido y pedir confirmación. La ubicación y una **vista previa** de compatibilidad ya vienen calculadas; etiquetarlas como preliminares. Reenviar con `confirm_activity: true` o con el nombre/código elegido. |
| `needs_address` | Pedir o corregir la dirección. |
| `partial` | Mostrar lo obtenido y lo que falta (según `warnings`); **no** comunicar "no permitido" por datos incompletos. |
| `resolved` | Caso resuelto. Sigue siendo orientación, no una habilitación. |

Reglas de presentación:
- HTTP `200` incluye estados parciales: decidir la pantalla por `status`, `warnings`, `activity.confirmation_required`, `compatibility.activity_confirmation_required`, `procedures.status` y `trace.persistence_status`.
- Nunca presentar `compatibility.status: "compatible"` como garantía de habilitación. Requisitos/documentos con `conditional: true` deben mostrarse como condicionales.
- Mostrar el origen de cada bloque con `sources`; no mezclar datos de fuentes distintas sin conservar su procedencia.

**Valores que pueden venir en `null` legítimamente:** `query.address_extracted` (si se envió `address`); `surface_m2`/`street_width_m`/`frontage_m` (si el usuario no los dio: la superficie del lote no es la del local); `territory.parcel.geometry` (sin fuente geométrica o `include_geometry=false`; ver `geometry_status`); `territory.land_use` vacío (RUS no cargado, opcional); `sources[].checksum_sha256`; `procedure_type_mapping.annex_ii_activity_name`.

## 5. Advertencias (`warnings`)

| Grupo | Códigos |
|---|---|
| Actividad | `ACTIVITY_CONFIRMATION_REQUIRED`, `ACTIVITY_CATALOG_MAPPING_PROVISIONAL`, `ACTIVITY_NOT_FOUND_IN_CATALOG`, `ACTIVITY_CODE_AND_NAME_CONFLICT`, `ACTIVITY_CODE_NOT_FOUND_NAME_USED`, `ACTIVITY_LABEL_NOT_MATCHED_TO_CATALOG_CODE` |
| Ubicación y parcela | `ADDRESS_REQUIRED`, `LOCATION_NOT_PROVIDED`, `PARCEL_NOT_RESOLVED`, `PARCEL_MATCH_AMBIGUOUS`, `PARCEL_RESOLVED_BY_NEAREST_GEOMETRY_REQUIRES_CONFIRMATION`, `ADMINISTRATIVE_DATA_INCOMPLETE` |
| Geometría | `PARCEL_GEOMETRY_SOURCE_NOT_CONFIGURED`, `PARCEL_GEOMETRY_SOURCE_VERSION_NOT_CONFIGURED`, `PARCEL_GEOMETRY_NOT_INCLUDED`, `PARCEL_GEOMETRY_UNAVAILABLE`, `PARCEL_GEOMETRY_SOURCE_FAILED`, `PARCEL_GEOMETRY_CACHE_WRITE_FAILED` |
| Urbanismo | `URBAN_RULE_NOT_FOUND`, `URBAN_COMPATIBILITY_INSUFFICIENT_DATA`, `SPECIAL_DISTRICTS_TABLE_UNAVAILABLE`, `LAND_USE_DATASET_EMPTY_OPTIONAL`, `LAND_USE_NO_OBSERVATIONS_FOR_PARCEL`, `LAND_USE_TABLE_UNAVAILABLE`, `LAND_USE_SCHEMA_UNAVAILABLE_OPTIONAL` |
| Trámites | `ACTIVITY_MAPPING_NOT_FOUND`, `ACTIVITY_TRAMITE_MAPPING_REQUIRES_REVIEW`, `ACTIVITY_TRAMITE_MAPPING_MIGRATION_REQUIRED`, `PROCEDURE_DETAILS_NOT_LOADED`, `PROCEDURE_CONTENT_INCOMPLETE` |
| IA | `AI_INPUT_INTERPRETER_UNAVAILABLE`, `AI_INPUT_INTERPRETER_CANDIDATE_REJECTED` |
| Auditoría (operativas) | `QUERY_AUDIT_PERSISTENCE_UNAVAILABLE`, `QUERY_AUDIT_SCHEMA_LEGACY`, `QUERY_AUDIT_TABLE_OR_REQUIRED_COLUMNS_UNAVAILABLE`, `QUERY_AUDIT_RESPONSE_TRACE_UPDATE_FAILED`, `QUERY_EVIDENCE_PERSISTENCE_FAILED`, `QUERY_EVIDENCE_SCHEMA_UNAVAILABLE` |

El frontend traduce los códigos a mensajes claros y conserva el código en los logs. Los terminados en `_OPTIONAL` no requieren mostrar nada al usuario.

## 6. Errores HTTP

Formato único:

```json
{ "error": { "code": "VALIDATION_ERROR", "message": "Hay campos faltantes o inválidos en la solicitud.",
             "request_id": "<uuid>", "details": { "fields": [ { "location": ["body","surface_m2"], "type": "greater_than",
             "message": "Input should be greater than 0", "hint": "Revisá el tipo, formato y restricciones del campo indicado." } ] } } }
```

Mostrar `error.message` (en español) y guardar `error.request_id` para soporte. **No** leer `detail` ni `message` en la raíz.

| HTTP | `error.code` | Acción en la UI |
|---|---|---|
| 400 | `BAD_REQUEST`, `INVALID_REQUEST_ID` | Corregir la solicitud (o el header `X-Request-ID`, que debe ser UUID). |
| 404 | `ADDRESS_NOT_FOUND`, `PARCEL_NOT_FOUND`, `NOT_FOUND` | Permitir corregir la búsqueda. |
| 410 | `ENDPOINT_RETIRED` | Migrar al endpoint indicado en `error.details.reason`. |
| 422 | `VALIDATION_ERROR`, `INPUT_REQUIRED`, `INVALID_INPUT` | Marcar los campos de `error.details.fields`. |
| 429 | `RATE_LIMITED` | Esperar los segundos del header `Retry-After` (también `error.details.retry_after_seconds`). No reintentar en bucle. |
| 502 | `UPSTREAM_ERROR` | Proveedor externo (USIG) caído: error recuperable con botón de reintento. |
| 503 | `SERVICE_UNAVAILABLE`, `DATABASE_CORE_SCHEMA_INCOMPATIBLE` | Servicio no disponible; conservar `request_id`. |
| 500 | `INTERNAL_ERROR` | Mensaje genérico; nunca se exponen trazas. |

Headers en todas las respuestas: `X-Request-ID` (se puede enviar uno propio, UUID) y `X-Process-Time-ms`. CORS permite solo los orígenes configurados (`GET`, `POST`).

## 7. Mapa

- Marcador: `location.latitude/longitude`. Texto: `location.address_normalized`. Enlace externo: `location.usig_map_url`.
- Polígono: solo si `geometry` es un GeoJSON real. `geometry_status: "source_not_configured"` no significa que la parcela no exista.
- Ciudad 3D: solo como enlace externo informativo (no se embebe ni se consume como API).

## 8. Casos de prueba de contrato (QA / frontend)

| Caso | Esperado |
|---|---|
| Actividad por código + dirección válida (Corrientes 2500, 1.5, 80 m²) | `200`, `resolved`, SMP `009-028-010B`, Balvanera/Comuna 3, mixtura 4, `compatible`, trámite `DDRR_CP`, `trace.persistence_status=stored` |
| "Cafetería" + dirección | `200`, `needs_activity_confirmation`, vista previa de compatibilidad, `next_action` |
| Texto libre con actividad, dirección y m² | `200`; `query.address_extraction_method` y `execution.ai_stages` reflejan cómo se interpretó |
| Sin dirección | `200`, `needs_address` |
| Body vacío / solo espacios | `422 INPUT_REQUIRED` |
| `surface_m2` ≤ 0, JSON inválido | `422 VALIDATION_ERROR` sin reflejar el valor ingresado |
| Dirección inexistente | `404 ADDRESS_NOT_FOUND` |
| USIG caído | `502 UPSTREAM_ERROR` |
| Parcela sin regla urbanística | `200`, `partial`, `insufficient_data`, nunca "sin restricciones" |
| Mapeo Anexo II condicional / sin correspondencia | `200`, `partial`, alternativas sin tipo por defecto |
| Más de 30 consultas/min desde la misma IP | `429` con `Retry-After` |
| `POST /queries` | `410 ENDPOINT_RETIRED` |
| Origen no autorizado (navegador) | sin headers CORS |

Los casos automatizados están en `tests/test_territory_api.py`, `tests/test_rate_limit.py` y `tests/test_integration_local.py`.

## 9. Límite de responsabilidad

SGI ofrece una orientación preliminar construida desde las fuentes integradas. No emite permisos, certificados ni decisiones vinculantes. Las fuentes tienen fechas de corte: mostrarlas junto con sus advertencias y derivar al enlace oficial cuando corresponda.
