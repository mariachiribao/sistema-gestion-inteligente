# SGI — Contrato de API para `/territory` (propuesta v1)

**Objetivo:** permitir que Back y Front trabajen en paralelo contra un contrato estable. Este documento define el contrato recomendado; antes de activarlo, comparar la firma actual del endpoint con el request/response indicados y mantener temporalmente un alias si ya existen consumidores.

## 1. Responsabilidad del endpoint

`/territory` recibe una dirección en CABA y devuelve la información territorial que el backend pudo resolver: dirección normalizada, coordenadas, parcela/SMP, barrio/comuna, geometría opcional para el mapa, mixturas y distritos especiales disponibles.

No determina todavía si una actividad comercial está permitida ni qué trámites corresponden. Ese análisis debe combinar después la parcela/mixtura con la actividad y sus reglas, y luego con los procedimientos aplicables.

## 2. Contrato HTTP propuesto

- Método: `POST`
- Ruta: `/territory`
- Request JSON:

```json
{
  "address": "Corrientes 2500, CABA",
  "include_geometry": true
}
```

`address` es obligatorio; `include_geometry` es opcional y por defecto `true` para que el Front pueda dibujar la parcela en el mapa. Si el proyecto ya consume otra firma (por ejemplo, `GET` con query string), no cambiarla sin coordinar: conservar un adaptador temporal y documentar una única respuesta canónica.

## 3. Respuesta de éxito

```json
{
  "request_id": "uuid-de-ejemplo",
  "status": "resolved",
  "query": {
    "address_input": "Corrientes 2500, CABA",
    "address_normalized": "CORRIENTES AV. 2500"
  },
  "location": {
    "latitude": -34.604792,
    "longitude": -58.401981,
    "crs": "EPSG:4326"
  },
  "territory": {
    "parcel": {
      "smp": "SMP_REAL_RESUELTO",
      "partida_ma": null,
      "geometry": null
    },
    "administrative": {
      "barrio": { "id": null, "name": "Balvanera" },
      "comuna": { "id": 3, "name": "Comuna 3" }
    },
    "urbanism": {
      "status": "available",
      "mixturas": [],
      "special_districts": [],
      "source": {
        "code": "codigo_urbanistico",
        "version": null
      }
    }
  },
  "resolution": {
    "parcel_match_method": "usig_smp",
    "warnings": []
  },
  "sources": [
    { "code": "usig", "version": "rest" },
    { "code": "parcelas", "version": null },
    { "code": "codigo_urbanistico", "version": null }
  ]
}
```

Este JSON es una **plantilla ilustrativa**, no el resultado garantizado de la dirección del ejemplo. `SMP_REAL_RESUELTO` debe sustituirse por el SMP obtenido de la base; `geometry: null` representa que el ejemplo no incluye coordenadas de geometría. En una respuesta real con `include_geometry=true` y parcela encontrada, `geometry` debe ser una geometría GeoJSON `Polygon` o `MultiPolygon`, con coordenadas en orden `[longitud, latitud]`. No se deben inventar los valores de mixtura ni de distritos.

### Campos y reglas

| Campo | Contrato |
|---|---|
| `request_id` | Identificador de diagnóstico para cruzar respuesta con logs. |
| `status` | `resolved` si se identificó una parcela canónica; `partial` si hay ubicación/coordenadas pero no se pudo resolver parcela. |
| `query.address_input` | Texto original recibido, sin reemplazarlo. |
| `query.address_normalized` | Dirección normalizada por el servicio de geocodificación, si se obtuvo. |
| `location` | Coordenadas WGS84/EPSG:4326. Si faltan, devolver `null` o usar el error documentado; no inventarlas. |
| `territory.parcel.smp` | SMP canónico de `parcels.smp`, cuando la parcela está resuelta. |
| `territory.parcel.partida_ma` | Partida matriz, puede ser `null`. |
| `territory.parcel.geometry` | GeoJSON de una sola parcela; `null` si no se incluye o no hay parcela. No devolver el polígono de toda la ciudad. |
| `territory.administrative` | Barrio y comuna enlazados por la parcela. Cada objeto puede ser `null` si no se dispone del dato. |
| `urbanism.status` | `available` cuando hay registro de reglas de esa parcela; `unavailable` cuando no existe. |
| `urbanism.mixturas` | Lista ordenada, sin nulos, derivada de `uso_1`, `uso_2`, `uso_3`. Conservar los códigos numéricos; no interpretarlos como nombres legales sin un diccionario validado. |
| `urbanism.special_districts` | Lista de pares de códigos `{group_code, special_code}`. Lista vacía solo significa que no hay filas para esa parcela en la versión cargada; con `status=unavailable` no debe mostrarse como “sin distrito especial”. |
| `resolution.parcel_match_method` | `usig_smp`, `postgis_contains`, `postgis_nearest` u otro método explícitamente documentado. |
| `resolution.warnings` | Advertencias como `PARCEL_NOT_RESOLVED`, `URBAN_RULES_UNAVAILABLE`, `GEOMETRY_OMITTED`. |
| `sources` | Versiones/procedencia de los datos disponibles. Una versión desconocida puede ser `null`; no inventar etiquetas. |

Los valores que salen de la base deben tener un único criterio de nombres y tipos. Se recomienda usar siempre `snake_case` en JSON.

## 4. Resolución de parcela y SMP

Orden recomendado:

1. Normalizar/geocodificar la dirección y obtener coordenadas si el proveedor las ofrece.
2. Si USIG devuelve un SMP válido, normalizar su formato y buscarlo contra `parcels.smp`. Si coincide, usar la parcela local como identidad canónica.
3. Si falta el SMP o no existe en el catálogo cargado, intentar los mecanismos de recuperación disponibles (por ejemplo, reverse geocoding) y contrastar con las parcelas locales.
4. Usar PostGIS como fallback espacial: primero una relación inequívoca con la geometría; una búsqueda por proximidad debe tener umbral explícito y devolver `postgis_nearest` para que la coincidencia no parezca exacta.
5. Si hay varias parcelas candidatas, no elegir arbitrariamente ni guardar una coincidencia dudosa como canónica. Devolver `partial` con una advertencia diagnóstica.
6. La caché `geocoding_cache` acelera consultas; no reemplaza `parcels` ni debe ser la fuente final de barrio, comuna, geometría o reglas urbanísticas.

La respuesta puede tener `status=resolved` y `urbanism.status=unavailable`: la parcela fue resuelta, pero faltan reglas urbanísticas. No convertirlo en un error HTTP general.

## 5. Errores HTTP recomendados

Unificar los errores con esta forma:

```json
{
  "error": {
    "code": "ADDRESS_NOT_FOUND",
    "message": "No pudimos ubicar esa dirección en CABA.",
    "request_id": "uuid-de-ejemplo"
  }
}
```

| HTTP | `error.code` | Cuándo |
|---|---|---|
| `422` | `INVALID_REQUEST` | Dirección vacía, formato inválido o request que no pasa validación. |
| `404` | `ADDRESS_NOT_FOUND` | El proveedor pudo responder, pero no logró ubicar la dirección. |
| `422` | `ADDRESS_OUTSIDE_CABA` | Se identificó una ubicación fuera del área que cubre el MVP. |
| `503` | `GEOCODING_UNAVAILABLE` | El proveedor externo no responde o está temporalmente inaccesible. No afirmar que la dirección no existe. |
| `500` | `INTERNAL_ERROR` | Error no esperado; no incluir SQL, credenciales ni trazas en el mensaje público. |

Si el address se ubicó pero no tiene parcela local, responder `200` con `status=partial`, siempre que se disponga de coordenadas. Así el Front puede mostrar la ubicación y explicar qué dato falta.

## 6. Qué exponer ahora y qué dejar para la próxima fase

### MVP actual — listo para conectar

- Texto de dirección original y normalizada.
- Latitud/longitud.
- SMP de la parcela local, si se resolvió.
- Partida matriz, si existe.
- Barrio y comuna según catálogos enlazados.
- Geometría de la parcela para dibujarla (opcional por request).
- Mixturas del Código Urbanístico (`uso_1`–`uso_3`) como códigos numéricos.
- Códigos de distritos especiales.
- Estado de resolución, advertencias y fuentes/versiones disponibles.

### Próximas fases — no simular como si ya estuvieran resueltas

- Evaluación de compatibilidad actividad–mixtura usando `activities`, `activity_aliases` y `activity_use_rules`.
- Explicación de condiciones, restricciones y excepciones con evidencia normativa.
- Integración de observaciones de usos del suelo como contexto, separadas de la regla normativa.
- Reglas de edificabilidad/altura, solo cuando el dato esté cargado y validado en el esquema vigente.
- Procedimientos, requisitos y documentos aplicables a la actividad.
- Consulta asistida por IA/RAG y trazabilidad de sus fuentes.

Los códigos `group_code` y `special_code` deben permanecer códigos en esta etapa; no inferir su significado jurídico por el código solo.

## 7. Instrucciones para Front

- Consumir únicamente el backend; no conectar el navegador directamente a PostgreSQL ni usar la `service_role` de Supabase.
- Tomar la base de API de una variable de entorno, por ejemplo `VITE_API_BASE_URL` o `NEXT_PUBLIC_API_BASE_URL`.
- Usar `/docs` y `/openapi.json` de FastAPI como fuente de verdad del contrato publicado.
- Construir la UI según `status`, `urbanism.status` y `resolution.warnings`; no inferir “no permitido” cuando faltan reglas.
- Si `geometry` es `null`, mostrar el pin de coordenadas cuando existan y no intentar dibujar el polígono.
- Manejar los errores HTTP usando `error.code`, no comparando el texto de `message`.
- Usar fixtures mock para avanzar antes de que el endpoint quede alineado; después sustituirlos por respuestas reales sin cambiar los tipos.

## 8. Instrucciones para Back

- Validar request/response con modelos Pydantic explícitos.
- Mantener el acceso a datos en repositorios; el servicio orquesta geocodificación, resolución de parcela y armado de respuesta.
- Evitar joins que dupliquen la fila principal por cada distrito especial: agregar los distritos como JSON o consultarlos en una segunda query dentro de la misma conexión.
- Generar geometría con `ST_AsGeoJSON` solo para la parcela resuelta y solo cuando se solicita.
- No incluir el objeto original completo de USIG como contrato público; guardarlo en la caché y mapear solo campos estables al DTO.
- Configurar CORS para los orígenes de desarrollo del Front mediante variable de entorno.
- No devolver errores SQL/stack traces al cliente.
- Mantener pruebas de contrato para respuesta resuelta, parcial, sin dirección, proveedor caído y reglas urbanísticas ausentes.

## 9. Checklist de aceptación de integración

- [ ] La documentación Swagger refleja el request y response acordados.
- [ ] Una dirección conocida devuelve coordenadas y, cuando corresponde, el SMP que existe en `parcels`.
- [ ] `resolved_parcel_id` de la caché apunta a la parcela encontrada si se persiste esa relación.
- [ ] Barrio/comuna salen de la relación local de parcela cuando se resolvió, no de una etiqueta inferida.
- [ ] La geometría es GeoJSON válido EPSG:4326 y no incluye otras parcelas.
- [ ] Una parcela sin reglas urbanísticas devuelve `urbanism.status=unavailable`, no “sin restricciones”.
- [ ] Los distritos especiales se devuelven como lista, sin repetir la parcela en la respuesta.
- [ ] Las coincidencias por proximidad se etiquetan como tales y tienen un umbral documentado.
- [ ] Un error del proveedor externo no se convierte en “dirección inexistente”.
- [ ] CORS permite el origen de desarrollo de Front y no expone credenciales de Supabase.
- [ ] Se prueban respuestas reales y parciales en Postman y desde el navegador.
