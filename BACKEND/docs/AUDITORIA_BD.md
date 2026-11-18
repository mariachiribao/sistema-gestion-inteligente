# Auditoría de la base de datos y la configuración del backend

Fecha: 17/11/2026 · Rama: `backend` · Proyecto Supabase vinculado: `raasjpkwkkkukutrfnjg` (PostgreSQL 17.11, 136 MB).
Método: lectura con el MCP de Supabase (solo `SELECT` y advisors) y revisión del repositorio. No se modificó producción.

---

## 1. Hallazgos priorizados

| # | Sev. | Hallazgo | Evidencia | Acción |
|---|---|---|---|---|
| 1 | **Crítica** | **Drift del historial de migraciones.** Producción registra 8 migraciones; 4 de ellas no existen en ninguna rama. El repo tiene 9 migraciones que no figuran como aplicadas, pero cuyo esquema ya está en producción (se ejecutaron a mano). Una de ellas, `20261008100000_schema_mvp_final.sql`, hace `DROP TABLE … CASCADE` de todas las tablas. | `supabase_migrations.schema_migrations` vs `supabase/migrations/` (ver §4) | Reconciliar con baseline (§5). Nadie debe correr `db push` hasta cerrar la reconciliación. |
| 2 | Alta | **Privilegios residuales de `anon`/`authenticated`.** RLS está habilitado en las 27 tablas (sin políticas: el backend usa el rol `postgres`), pero ambos roles conservan `TRUNCATE`, `REFERENCES` y `TRIGGER` en todas las tablas. `TRUNCATE` **no está sujeto a RLS**. Además, los *default privileges* del rol `postgres` en `public` otorgan `Dxtm` a `anon`/`authenticated`/`service_role` en las tablas nuevas. | `information_schema.role_table_grants`, `pg_default_acl` | Migración de endurecimiento (Fase 2): `REVOKE ALL` + `ALTER DEFAULT PRIVILEGES FOR ROLE postgres … REVOKE`. Los *default privileges* de `supabase_admin` no se pueden cambiar desde `postgres`: quitar `public` de **API → Exposed schemas** en el panel (el frontend no usa PostgREST). |
| 3 | Media | **RAG vacío.** `document_chunks` = 0, `ai_models` = 0, 8 `documents` sin fragmentos. El índice `ix_document_chunks_tsv` (`to_tsvector('spanish', content)`) no sirve para búsquedas sin acentos ni por `heading_path`. | conteos MCP; `pg_indexes` | Migración RAG (Fase 4). La columna `embedding halfvec(1024)` y el índice HNSW (`halfvec_cosine_ops`) se reutilizan. |
| 4 | Media | **27 FKs sin índice** (advisor INFO). La mayoría son `source_version_id` en tablas chicas. | Performance Advisor | Indexar solo las útiles: `query_evidence.document_chunk_id`, `query_runs.activity_id`, `parcels.comuna_id`, `document_chunks.embedding_model_id`. |
| 5 | Baja | 18 índices "sin uso" (advisor INFO). Tráfico de staging bajo; no son evidencia suficiente para borrarlos. | Performance Advisor | No borrar. Revisar al abrir al público. |
| 6 | Info | `rls_enabled_no_policy` ×27 (advisor INFO). Es intencional: sin políticas, `anon`/`authenticated` no ven filas. | Security Advisor | Documentado; sin cambios. |
| 7 | Baja | Calidad de datos: 152 parcelas sin `urban_parcel_rules`; 1 `activity_aliases` con `source_version_id` NULL; 53 filas vencidas en `geocoding_cache`. | consultas de integridad | Revisar el alias en Fase 2. La limpieza de caché ya la hace `scripts/cleanup_cache.py`. |
| 8 | Media | **`query_runs` nunca llega a `completed` en modo determinista**: 101 `partial/deterministic`, 0 `completed/deterministic`. Puede ser correcto (el caso piloto requiere confirmar el rubro provisional), pero debe verificarse con el smoke. | `SELECT status, execution_mode, count(*) FROM query_runs …` | Verificar en Fase 1 (smoke local) y documentar. |

### Lo que está bien
- 0 SMP duplicados, 0 `urban_parcel_rules` huérfanas, 0 `query_evidence` huérfanas, 0 duplicados `(parcel_id, source_version_id)`.
- 53 FKs y 36 CHECKs; `source_versions` con índice único parcial `uq_source_versions_active` (una versión activa por fuente).
- Extensiones en el esquema `extensions`: `postgis 3.3.7`, `vector 0.8.2`, `unaccent`, `pgcrypto`, `pg_trgm`, `uuid-ossp`, `pg_stat_statements`. `spatial_ref_sys` no está en `public`.
- Única función de `public`: `rls_auto_enable()` (`SECURITY DEFINER`, `search_path=pg_catalog`, sin `EXECUTE` para `anon`). El *event trigger* `ensure_rls` habilita RLS automáticamente en tablas nuevas.
- `DATABASE_URL` usa el pooler en **modo sesión (puerto 5432)**: compatible con psycopg y sentencias preparadas.

### Estado de las acciones (actualizado)
| # | Estado | Detalle |
|---|---|---|
| 1 | ✅ Resuelto 17/11/2026 | Baseline + `migration repair` (§4). |
| 2 | ✅ Resuelto 17/11/2026 | Migración `20261118100000_security_hardening` aplicada en producción tras backup (`F:\SGI_backups\2026-11-18-hardening\`). Verificado por MCP: 0 privilegios de `anon`/`authenticated` en `public`, 0 default privileges de `postgres` hacia ellos, RLS 27/27, conteos sin cambios. Security Advisor: solo el INFO esperado `rls_enabled_no_policy`. **Pendiente manual:** quitar `public` de *API → Exposed schemas* en el panel. |
| 4 | ✅ Parcial | Índices creados: `ix_query_evidence_document_chunk`, `ix_query_runs_activity`, `ix_document_chunks_embedding_model`. El resto de FKs sin índice son tablas chicas; no se indexan. |
| 7 | ✅ Revisado | El alias con `source_version_id` NULL es "Cafetería" → 1.5 (provisional), definido por el equipo: **no** proviene de una fuente oficial, por lo que NULL es correcto. Documentado con `COMMENT ON TABLE activity_aliases`. |
| 8 | ✅ Explicado | Una consulta `resolved` se guarda como `completed` (`app/repositories/queries.py:258`); se verificó en local. En producción ninguna llegó a `resolved`. |

## 2. Conteos y tamaños (producción, 17/11/2026)

| Tabla | Filas | Tamaño total |
|---|---:|---:|
| parcels | 318.046 | 57 MB |
| urban_parcel_rules | 317.894 | 41 MB |
| parcel_special_districts | 89.574 | 13 MB |
| activity_use_rules | 1.300 | 520 kB |
| activities / activity_aliases / activity_tramite_mappings | 325 / 326 / 325 | < 220 kB c/u |
| sources / source_versions / source_resources | 13 / 14 / 11 | < 80 kB |
| procedures / variants / requirements / documents / steps | 2 / 4 / 19 / 7 / 12 | < 64 kB |
| activity_procedures / procedure_rules | 0 / 0 | — |
| documents / document_chunks / ai_models | 8 / 0 / 0 | — |
| query_runs / query_evidence | 111 / 727 | 1 MB / 168 kB |
| geocoding_cache | 57 | 272 kB |
| parcel_geometries / land_use_observations | 0 / 0 | — |
| comunas / barrios | 15 / 48 | — |

Estimación del volcado local: < 0,5 GB con índices.

## 3. Esquema relevante para el RAG

- `document_chunks(id, document_id, chunk_index, content, heading_path, page_from, page_to, embedding halfvec(1024), embedding_model_id, embedded_at, embedding_status, embedding_claimed_at, embedding_claim_token, embedding_attempts, embedding_error)`.
- `documents(source_resource_id, document_key, title, document_type ∈ {normative, procedure, guide, form, annex, other}, authority_level ∈ {primary_normative, official_procedure, official_guidance, contextual, unknown})`.
- `source_versions.status ∈ {active, superseded, invalid, ingested}`; `query_runs.execution_mode ∈ {legacy, deterministic, ai_assisted}`; `query_evidence.evidence_type` sin CHECK.
- `ai_models(provider, model_name, model_type ∈ {embedding, chat, reranker}, dimension, is_active)`, con UNIQUE `(provider, model_name, model_type)`.

## 4. Reconciliación del historial de migraciones

### 4.1 Situación encontrada

| Versión | Nombre | En producción | En el repo | Observación |
|---|---|:---:|:---:|---|
| 20261005053943 | 001_initial_schema | ✅ | ✅ | |
| 20261005060000 | 002_runtime_contract_and_seed | ✅ | ✅ | |
| 20261005062000 | 003_smp_cache_recovery | ✅ | ✅ | |
| 20261005083600 | 002_runtime_hardening | ❌ | ✅ | prefijo duplicado |
| 20261005093000 | 003_simplify_urban_parcel_rules | ❌ | ✅ | prefijo duplicado; `DROP COLUMN` masivo |
| 20261005094000 | 004_embedding_claims | ✅ | ✅ | |
| 20261007020000 | 004_territory_data_contract | ✅ | ❌ | **no existe en ninguna rama** |
| 20261007170000 | 005_data_minimization_document_contract | ✅ | ❌ | **no existe en ninguna rama** |
| 20261007180000 | 006_relational_integrity_and_indexes | ✅ | ❌ | **no existe en ninguna rama** |
| 20261007200000 | 009_remove_cu_source_record_redundancy | ✅ | ❌ | **no existe en ninguna rama** |
| 20261008100000 | schema_mvp_final | ❌ | ✅ | **`DROP TABLE … CASCADE` de todas las tablas** |
| 20261008110000 | seed_reference_data_and_cuadro_usos | ❌ | ✅ | datos ya presentes en prod |
| 20261012100000 | activity_tramite_mappings | ❌ | ✅ | tabla ya presente en prod |
| 20261013100000 | optimize_territory_and_query_audit | ❌ | ✅ | esquema ya presente en prod |
| 20261013110000 | repair_activity_lookup_and_optional_context | ❌ | ✅ | |
| 20261013140000 | mvp_flow_completion | ❌ | ✅ | |
| 20261013150000 | repair_query_audit_schema | ❌ | ✅ | `execution_mode` ya presente en prod |

Riesgo: `supabase db push` se niega a correr con versiones remotas que faltan en local, y con `--include-all` aplicaría `schema_mvp_final` sobre los datos reales.

### 4.2 Plan acordado (baseline desde producción)
1. Respaldo en `F:\SGI_backups\2026-11-17\` (fuera del repo): esquema, datos y copia de `supabase_migrations.schema_migrations`.
2. `npx supabase migration fetch` para traer las 4 migraciones que solo existen en producción.
3. Mover las 17 migraciones históricas a `supabase/migrations_archive/` con un `README.md` que explique por qué no deben aplicarse.
4. Generar `supabase/migrations/<ts>_baseline_production.sql` con `db dump --linked` y revisar extensiones, funciones, triggers, índices (HNSW/GIN), grants y RLS. Excluir los esquemas administrados por Supabase.
5. Validar en local: Supabase local solo con el baseline más los datos, `npx supabase db diff --linked` vacío (o cada diferencia explicada), `scripts/check_db.py` y el smoke de `/territory`.
6. Con un "sí" explícito: `migration repair` en producción (solo cambia `supabase_migrations.schema_migrations`), y luego `migration list --linked` para confirmar.

### 4.3 Lo hecho (17/11/2026)
1. **Respaldos** en `F:\SGI_backups\2026-11-17\` (fuera del repo, con `SHA256SUMS.txt`): `schema.sql` (60 KB), `data.sql` (49 MB, `--data-only`) y `schema_migrations.sql` (historial remoto, incluye el SQL de las 8 migraciones registradas).
2. **`migration fetch`**: se trajeron las 8 migraciones remotas a `supabase/migrations_archive/remote/`. Las 4 que comparten versión con el repo (001–004_embedding) **difieren** de las del repo (60, 31, 17 y 9 líneas): lo ejecutado en producción no coincide con lo versionado. Las 13 del repo se movieron a `supabase/migrations_archive/repo/`. Ver `migrations_archive/README.md`.
3. **Baseline** `supabase/migrations/20261117120000_baseline_production.sql`: dump del esquema de producción más dos agregados:
   - un bloque `REVOKE` previo a los `GRANT`: una instancia nueva de Supabase concede `ALL` a `anon`/`authenticated`/`service_role` sobre lo que crea `postgres`, y sin ese bloque el entorno local quedaba **más permisivo que producción**;
   - el *event trigger* `ensure_rls`, que `pg_dump` no exporta.
   Incluye las 8 extensiones en su esquema (`extensions`/`vault`), 27 tablas con RLS, índices HNSW/GIN/GiST, constraints, identity, grants y default privileges. No incluye esquemas administrados por Supabase.
4. **Supabase local** (solo Postgres; resto de servicios excluidos con `-x`): baseline aplicado sin errores. Datos cargados desde el dump filtrado (`data_local_public.sql`), excluyendo `query_runs`, `query_evidence`, `geocoding_cache` (datos de usuarios) y los esquemas auth/storage. **Conteos idénticos a producción** en las 18 tablas cargadas.
5. **`npx supabase db diff --linked --schema public`**: una única diferencia, cosmética: `geocoding_cache_status_check` se recrea con la misma lista (`FOUND`, `NOT_FOUND`, `ERROR`). Al re-parsear, Postgres normaliza el `ARRAY[...]::varchar` con casts por elemento (artefacto conocido del ida y vuelta de `pg_dump`); es semánticamente idéntico.
6. **`scripts/check_db.py`** contra local: "Contrato base territorial compatible". **`scripts/smoke_territory.py`** contra la API local: `PASS`, `status=resolved` (Corrientes 2500 → SMP 009-028-010B, Balvanera, Comuna 3, mixtura 4, compatible, trámite confirmado, 6 fuentes, 8 evidencias). La corrida quedó como `completed/deterministic`: el hallazgo 8 no es un fallo de persistencia; en producción ninguna consulta llegó a `resolved` (confirmación pendiente o datos parciales).
7. **`migration repair` ejecutado en producción** (17/11/2026, con aprobación explícita): las 8 versiones previas quedaron como `reverted` y `20261117120000` como `applied`. Verificación: `migration list --linked` muestra local = remoto = `20261117120000`; `db push --linked --dry-run` devuelve "Remote database is up to date"; por MCP, el historial tiene una sola fila (`baseline_production`) y los datos están intactos (parcels 318.046, urban_parcel_rules 317.894, query_runs 111).

### 4.4 Comandos de reparación (solo tocan `supabase_migrations.schema_migrations`)
```bash
npx supabase migration repair --linked --status reverted 20261005053943 20261005060000 20261005062000 20261005094000 20261007020000 20261007170000 20261007180000 20261007200000
npx supabase migration repair --linked --status applied 20261117120000
npx supabase migration list --linked
```
Rollback: restaurar el historial con `schema_migrations.sql` del respaldo, o volver a marcar con `migration repair` las versiones opuestas.

## 5. Configuración (`.env` enmascarado vs `config.py` vs despliegue)

| Variable / archivo | Estado | Detalle |
|---|---|---|
| `BACKEND/.env.example` | **Falta** | No existe en ninguna rama, aunque la documentación lo menciona. |
| `OLLAMA_*` (8 variables) | Obsoletas | Se elimina Ollama del runtime (`config.py:33-43`). |
| `RAG_ENABLED=true` | Incoherente | No hay chunks ni modelo de embeddings registrado. Debe quedar en `false` hasta terminar la ingesta. |
| `RAG_VECTOR_WEIGHT` / `RAG_LEXICAL_WEIGHT` | Obsoletas | Se reemplazan por RRF (`RAG_RRF_K`, `RAG_MIN_SCORE`). |
| `EMBEDDING_DIMENSION` | Duplicada | Aparece dos veces, una con un espacio al final. |
| `APP_VERSION` | Incoherente | `.env` 0.1.0 · `config.py:14` 0.3.7 · `render.yaml` 0.3.5 · `API_SIMPLE_v1.md` 0.3.5. |
| `AI_PROVIDER`, `GEMINI_*`, `EMBEDDING_PROVIDER`, `EMBEDDING_MODEL` | Definidas pero no leídas | `config.py` no las conoce todavía (Fase 3). `GEMINI_API_KEY` está definida. |
| `POSTGRES_*`, `SUPABASE_URL`, `SUPABASE_*_KEY`, `SUPABASE_JWKS_URL` | No usadas por la app | Sobran para el runtime. Las claves de Supabase no deberían estar en el `.env` del backend si no se usan. |
| `DATABASE_URL` | OK | Pooler en modo sesión (5432). Si se cambia a 6543 (modo transacción), hay que pasar `prepare_threshold=None`. |
| `docker-compose.yml` | Roto | Referencia `docker/postgres/Dockerfile`, que no existe. Se reemplaza por el flujo de Supabase local. |
| `render.yaml` | Desactualizado | `APP_VERSION 0.3.5`, comentario sobre Ollama; faltan las variables de Gemini, RAG y rate limit. |
| `supabase/config.toml` | Detalle | `sql_paths=["./seed.sql"]`, pero el seed está en `seeds/`, así que no se ejecuta. `major_version=17` coincide con producción. |
