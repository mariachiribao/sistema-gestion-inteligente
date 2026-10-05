# Modelo territorial del MVP

## Clave de integración

El **SMP** es la clave principal para conectar:

`geocodificación → parcels → urban_parcel_rules → land_use_observations`

Las coordenadas se utilizan como fallback para localizar la parcela mediante PostGIS cuando todavía no se dispone del SMP.

## `urban_parcel_rules`

La tabla mantiene únicamente los campos que el MVP necesita consultar de forma determinista:

| Campo | Uso |
|---|---|
| `smp` | Clave territorial e integración con otras fuentes |
| `seccion`, `manzana`, `parcela` | Identificación catastral descompuesta |
| `zona_1`, `zona_2` | Contexto de zonificación |
| `uso_1`, `uso_2`, `uso_3` | Usos urbanísticos asociados |
| `cpu_base` | Referencia al Código Urbanístico aplicable |
| `cpu_obs` | Observaciones urbanísticas relevantes |
| `barrio`, `comuna` | Contexto territorial directo |
| `source_version_id` | Proveniencia temporal de los datos |
| `raw` | Payload original completo de la fuente |

Los demás atributos del dataset original no se exponen como columnas operativas. La migración `005_simplify_urban_parcel_rules.sql` elimina esas columnas después de comprobar que los valores originales estén preservados en `raw`.

## API

`GET /api/v1/territory` devuelve el contexto normalizado, sin exponer `raw` innecesariamente al frontend o al modelo de IA.

`GET /api/v1/territory/postgis-check` es un endpoint de diagnóstico disponible fuera de producción para verificar si un punto cae dentro de una o más parcelas.
