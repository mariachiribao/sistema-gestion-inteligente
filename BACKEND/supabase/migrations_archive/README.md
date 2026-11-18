# Migraciones archivadas — NO APLICAR

Esta carpeta guarda el historial de migraciones anterior a la reconciliación del 17/11/2026.
La CLI de Supabase **no** lee esta carpeta (solo `supabase/migrations/`). Los archivos se conservan como registro histórico y de auditoría.

## Por qué se archivaron

El historial de producción (`supabase_migrations.schema_migrations`) y el del repositorio habían divergido:

- Producción registraba 8 migraciones. Cuatro de ellas no existían en ninguna rama del repo:
  `20261007020000_004_territory_data_contract`, `20261007170000_005_data_minimization_document_contract`,
  `20261007180000_006_relational_integrity_and_indexes` y `20261007200000_009_remove_cu_source_record_redundancy`.
  Se trajeron con `npx supabase migration fetch` y se guardan aquí.
- El repo tenía 9 migraciones que nunca se registraron en producción, aunque su esquema sí estaba aplicado (se ejecutaron a mano).

Estructura:
- `remote/`: las 8 migraciones registradas en producción, tal como se ejecutaron (`migration fetch`).
- `repo/`: las 13 migraciones que había en el repositorio.
- `seeds/`: seed del trámite piloto (13/10/2026); sus datos ya están en producción.

Agregada el 18/11/2026: `repo/20261021133000_add_postgis_to_geocoding_cache.sql` llegó desde `main` (commit del 21/10) al integrar `main` en `backend`. Su efecto (`geom`, `provider`, `status`, `gkba_x/y` en `geocoding_cache`, el UNIQUE `(query_key, provider)` y el índice GiST) ya está en producción y en el baseline. Dejarla en `supabase/migrations/` haría fallar `db push`, porque su fecha es anterior a la última migración aplicada.

El estado real de producción quedó capturado en una única migración de baseline,
`supabase/migrations/*_baseline_production.sql`, generada con `npx supabase db dump --linked` y validada en local con `npx supabase db diff --linked`.
El historial remoto se alineó con `npx supabase migration repair` (ver `docs/AUDITORIA_BD.md`, §4).

## ⚠️ Peligro

- **`20261008100000_schema_mvp_final.sql` hace `DROP TABLE … CASCADE` de todas las tablas.** Ejecutarla en producción borraría parcelas, reglas, catálogo y auditoría.
- `20261005093000_003_simplify_urban_parcel_rules.sql` y `20261013100000_optimize_territory_and_query_audit.sql` eliminan columnas.
- Varias fallan o abortan si las tablas ya tienen datos.

## Reglas

1. No copies ningún archivo de esta carpeta a `supabase/migrations/`.
2. No ejecutes estos archivos con `psql`, el SQL Editor ni el MCP.
3. Todo cambio de esquema nuevo va como migración nueva en `supabase/migrations/`, desde la rama `backend`, probada en Supabase local y aplicada con `npx supabase db push --linked` después de un `--dry-run` y un respaldo.
