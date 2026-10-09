# `/territory` — matriz de pruebas para Back, Front y QA

Contrato de referencia: `territory-api-contract-v1.md`. Los mocks incluidos son datos ficticios para UI; nunca deben usarse como valores esperados de integración con Supabase.

| ID | Caso | Resultado esperado | Validación clave |
|---|---|---|---|
| T01 | Dirección conocida, USIG devuelve SMP cargado | `200`, `status=resolved` | `territory.parcel.smp` coincide con `parcels.smp`; método `usig_smp`. |
| T02 | Dirección conocida, API no devuelve SMP, parcela recuperada con método alternativo fiable | `200`, `status=resolved` | SMP proviene de la parcela local; se guarda/reutiliza `resolved_parcel_id` si aplica. |
| T03 | Dirección geocodificada, no se puede resolver parcela | `200`, `status=partial` | Coordenadas presentes; SMP/geometry pueden ser `null`; warning `PARCEL_NOT_RESOLVED`. |
| T04 | Parcela encontrada, sin fila en `urban_parcel_rules` | `200` | `status=resolved`, `urbanism.status=unavailable`; nunca afirmar “sin restricciones”. |
| T05 | Regla disponible y sin distritos especiales | `200` | `urbanism.status=available`, `special_districts=[]`; no es lo mismo que regla no disponible. |
| T06 | Dirección vacía o JSON mal formado | `422` | Error con código estable `INVALID_REQUEST`. |
| T07 | Dirección que el proveedor no ubica | `404` | `ADDRESS_NOT_FOUND`. |
| T08 | Proveedor USIG inaccesible | `503` | `GEOCODING_UNAVAILABLE`, no `ADDRESS_NOT_FOUND`. |
| T09 | Dirección fuera de CABA | `422` | `ADDRESS_OUTSIDE_CABA`. |
| T10 | `include_geometry=true` y parcela resuelta | `200` | GeoJSON válido, CRS 4326, orden `[lon, lat]`, solo la parcela encontrada. |
| T11 | `include_geometry=false` | `200` | La respuesta no incluye geometría o la deja en `null`, conforme al contrato. |
| T12 | Dirección sobre un borde o con varias parcelas candidatas | `200` parcial si no hay resolución inequívoca | No elegir arbitrariamente; advertencia y método de resolución explícitos. |
| T13 | Consulta repetida | `200` | La caché se reutiliza cuando corresponde y la respuesta pública no cambia de forma. |
| T14 | CORS desde origen de Front | Respuesta accesible desde navegador | Origen permitido desde configuración; no exponer claves Supabase. |
| T15 | Revisar Swagger | `/docs` y `/openapi.json` disponibles | Request, enums, campos nullable y respuestas de error documentados. |

## Antes de dar el contrato por cerrado

1. Ejecutar una prueba real con una dirección que el equipo ya haya validado y verificar el SMP de la tabla `parcels`.
2. Consultar una parcela con regla urbanística y otra sin regla.
3. Abrir el Front desde su origen local y probar CORS desde el navegador, no solo desde Postman.
4. Guardar ejemplos de respuesta real (anonimizando direcciones de personas, si las hubiera) para el README de integración.
