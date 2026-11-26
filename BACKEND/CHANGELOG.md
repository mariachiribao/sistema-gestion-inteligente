# Changelog — SGI Backend

Formato: una sección por versión, de la más reciente a la más antigua. Estado actual y pendientes → [docs/ESTADO.md](docs/ESTADO.md).

## 0.6.0 — 25/11/2026 (en desarrollo)

**Un solo modelo de caso: el panel cambia con el chat** (contratos `/territory` 1.3 y `chat-1.1`, aditivos).
- Datos del local declarados (`premises`: entrepiso, tipo de ubicación, accesibilidad, productos excluidos, régimen específico, PH). Con el dato, cada condición `self_check` de la vía pasa a `met`/`not_met` con `origin: "declared"`; sin dato sigue "verificá vos". El chat los reconoce de forma determinista ("el local no tiene entrepiso", "está en una galería", "es PH") en `app/services/premises_extraction.py`.
- Máximo efectivo de superficie: nuevo check `surface_max_effective_m2` cuando el Cuadro de Usos 3.3 de la mixtura es más estricto que los 200 m² de la vía (1.5.3 en mixtura 1: 100 m²). Las evaluaciones de compatibilidad traen `max_surface_m2`.
- Costo estructurado con fuente: `procedure_variants.cost` (migración `20261125100000`): DDRR_E = "Gratuito, según la Ley Tarifaria vigente" (F-05). Sin dato, `null`.
- `case_requirements` en `/territory`: requisitos y documentación agrupados en `required` / `conditional` / `self_check`, con estado y `pending` (qué dato desbloquea cada ítem).
- `/chat`: `case_fields` (datos del caso con su origen: chat, form, document, system), `changes` (antes → ahora, para resaltar en el panel), `pending_checks` (datos del local por confirmar; la IA decide cuándo preguntarlos) y `address_not_found`.

**Tramitación asistida: expediente simulado del trámite exprés 1.5.3** — contrato en [docs/api/EXPEDIENTE.md](docs/api/EXPEDIENTE.md).
- El expediente es la conversación (`conversation_id`), con token propio (`X-SGI-Case-Token`, solo se guarda su sha256) y vencimiento de 72 h sin actividad (migración `20261125110000`).
- Flujo declarativo versionado (`app/flows/ddrr_expres_1_5_3.v1.json`): 18 pasos de la guía del corpus en etapas A/B/C, documentos, declaraciones juradas, reglas con fuente, costo y derivaciones. Público en `GET /api/v1/flows/ddrr_expres_1_5_3`.
- Reglas deterministas (`app/services/case_rules.py`): cruces de titular, DNI y CUIT (dígito verificador), dirección del contrato **por SMP** (USIG), vigencia, superficie, entrepiso, reglamento PH y condiciones del art. 23 a). La IA lee; las reglas deciden.
- Lectura con IA multimodal (`app/services/document_extraction.py`): `LLMProvider.generate_json(attachments=…)`. Solo archivos del kit de muestra (lista blanca por sha256), caché por hash en `document_extractions`, cada lectura nueva cuenta en el tope diario. Los archivos no se guardan.
- Kit de muestra ficticio (`sample_kit/`, `scripts/build_sample_kit.py`) con errores a propósito. Evaluación con Gemini real (`scripts/eval_extraction.py`): 24/24 campos, 5/5 errores detectados, p50 4,7 s.
- Presentación simulada: certificados y oblea con la marca "SIMULACIÓN — sin validez oficial"; el QR solo codifica ese texto.
- Nuevas variables: `CASE_FILES_ENABLED`, `CASE_FILE_TTL_HOURS` (72), `CASE_FILE_MAX_UPLOAD_BYTES` (4 MB), `CASE_FILES_KIT_ONLY` (`true`), `AI_EXTRACTION_TIMEOUT_SECONDS` (30), `RATE_LIMIT_CASE_FILES_PER_MINUTE` (30). Dependencia nueva: `python-multipart`.
- `scripts/cleanup_cache.py` también borra expedientes vencidos.

**Cierre para la demo (26/11/2026)**
- **USIG por HTTPS caído** (el handshake TLS se corta; producción respondía 502 en `/territory`): `USIGClient` reintenta por HTTP si la conexión HTTPS falla y lo recuerda 10 minutos (datos públicos, sin credenciales). Mismo respaldo en la geocodificación inversa del frontend. Test `test_https_connect_failure_falls_back_to_http_and_remembers_it`.
- Costo de la vía: el repositorio de trámites arma las variantes por dos caminos (mapeo del Anexo II y detalle); el primero no leía `cost` y el chat lo devolvía vacío. Corregido.
- Migraciones `20261125100000` y `20261125110000` aplicadas y verificadas en Supabase local; integración local 8/8.
- `scripts/smoke_demo.py`: recorre la demo completa por HTTP (chat → caso 1.5.3 → expediente → kit con error → corrección → presentación → checklist → cierre). Uso: `python -m scripts.smoke_demo --base-url <API>`.

## 0.5.0 — 23/11/2026

**Chat conversacional (`POST /api/v1/chat`, `GET /api/v1/chat/{id}`)** — contrato en [docs/api/CHAT.md](docs/api/CHAT.md).
- Un solo endpoint para toda la conversación: la IA conduce (decide qué preguntar y cómo) a partir de un estado calculado de forma determinista (`app/services/chat_state.py`): datos validados, faltantes (`address`, `activity`, `activity_choice`, `surface_m2`) y opciones válidas con la vía de trámite de cada una.
- "quiero abrir una cafeteria en av corrientes 2500" ya no queda trabado en `needs_activity_confirmation`: el chat ubica el local, pregunta "¿con mesas o para llevar?" con botones (`quick_replies`) y "Para llevar. El local tiene 40 m2" resuelve 1.5.3 por la vía exprés.
- Extracción: primero determinista (alias, dirección, m²; "para llevar" se prueba junto con el alias del rubro ambiguo). La IA (`InputInterpreterService.interpret_turn`) solo se llama si eso no encontró nada, y todo lo que propone se valida: la opción elegida debe ser una de las vigentes y tener evidencia literal en el mensaje.
- Con el caso listo, las preguntas van al asistente RAG de siempre (citas validadas), con el historial de la conversación leído de la base. "¿Y si tuviera mesas?" o "¿y con 250 m²?" reevalúan el caso.
- Sin IA (proveedor caído, cuota o tope diario) responde un mensaje genérico con lo que falta y la conversación sigue (`execution.fallback = "deterministic"`).
- `ASSISTANT_DAILY_LLM_LIMIT` cuenta también las llamadas del chat. Nuevas variables: `CHAT_ENABLED`, `RATE_LIMIT_CHAT_PER_MINUTE` (20).
- Migración `20261123100000_chat_conversations`: `conversations`, `conversation_turns` (con RLS, sin acceso para anon/authenticated) y `query_runs.conversation_id`.
- `/territory` y `/assistant` no cambian de contrato.

**IA de respaldo y topes por modelo**
- `GEMINI_BACKUP_MODEL` (`gemini-3.1-flash-lite`, otra cuota): responde si el principal falla o llega a su tope diario, en el chat y en el asistente. Tope propio: `AI_BACKUP_DAILY_LIMIT` (100). `ASSISTANT_DAILY_LLM_LIMIT` pasa a contar solo el modelo principal. Con ambos agotados, el chat sigue con el respaldo sin IA y el asistente responde `unavailable`.
- Pausa por cuota: después de un 429, ese modelo falla al instante durante la espera que indica Gemini (60 s por defecto) y las llamadas pasan al respaldo sin gastar otro pedido.
- Las llamadas JSON del chat fallan rápido (15 s, sin reintentos en el principal) para pasar al respaldo; antes heredaban 30 s × 3 intentos (un turno llegó a 49 s con errores 503 de Gemini).

**Rendimiento del chat** (el primer smoke en Render tardó 19–24 s por turno):
- Topes diarios en una sola consulta por turno (antes 8: 2 tablas × 2 modelos × 2 etapas).
- Catálogo de rubros en memoria por 5 minutos (`ActivityRepository`, compartido con `/territory`): antes se recargaba completo en cada resolución, hasta 6 veces por turno.
- Vía de trámite de las opciones en memoria; caso, historial y uso de la IA se leen en paralelo; sin lectura de historial en conversaciones nuevas.
- El turno se guarda con una sola sentencia atómica (CTE) en autocommit: 1 viaje a la base en vez de 5 (~0,9 s → ~0,2 s desde Render).
- `trace.stages_ms` en la respuesta y en el log (`load`, `extract`, `evaluate`, `state`, `reply`, `save`) para ver dónde se va el tiempo. En local, un turno tarda 1,3–1,9 s y casi todo es la respuesta de Gemini. En Render, tras estos cambios, 10–12 s: el resto es `evaluate` (flujo de `/territory`, 5–8 s) porque Render corre en Oregón y Supabase en São Paulo (~200 ms por consulta).

**Evaluación con Gemini real** (`scripts/eval_chat.py`, `tests/chat_eval.jsonl`, 11 conversaciones / 20 turnos, sin base de datos): **20/20**, latencia p50 2,4 s. Cubre repregunta del rubro, respuesta libre ("se lo lleva caminando"), falta de dirección y de superficie, > 200 m² (la vía exprés no aplica), "¿y si pongo mesas?", pregunta antes de elegir (no inventa costos), fuera de alcance e inyección de instrucciones. Hallazgos corregidos:
  - "En Av. Corrientes 2500, para llevar" no resolvía el rubro (el alias se prueba ahora con cada fragmento del mensaje y la IA se consulta si queda una elección pendiente).
  - "¿Y si pongo mesas?" no funcionaba si la persona había llegado directo a 1.5.3: se guardan las alternativas del alias general.
  - Tras reevaluar, la IA preguntaba "¿querés que actualicemos?": ahora recibe qué cambió y cuenta el resultado nuevo.
- Integración contra Supabase local: 8/8, incluida la conversación completa de la cafetería con el flujo real.
- Tests: `tests/test_chat.py` (19, con el catálogo real de alias de cafetería y casos reales de `/territory`), `tests/test_chat_api.py` (6) y una conversación completa en `tests/test_integration_local.py`.

## 0.4.1 — 18/11/2026

**Flujo determinista (`/territory`)**
- Condiciones de la vía de trámite (`procedure_eligibility.py`): las variantes ya tenían condiciones estructuradas (exprés: ≤ 200 m², edificio no catalogado, sin área especial), pero nadie las evaluaba. Una consulta de 250 m² recibía "exprés" con estado `resolved`. Ahora cada variante trae `eligibility`, y si una condición conocida no se cumple el estado pasa a `partial`, con `PROCEDURE_VARIANT_CONDITIONS_NOT_MET` y `next_action`.
- Superficie en texto libre sin IA: "… de 40 m2 en …" completa `surface_m2` (`parameters.extracted_by_pattern`). Solo con unidad de área explícita, y nunca elige entre dos valores distintos. Antes dependía del intérprete de IA, que está apagado en producción.
- Cuadro de Usos: un dato faltante (ancho de calle, superficie mínima, frente) usaba `max()` sobre el ranking y podía **mejorar** un `not_compatible` a `conditional`. Ahora solo puede empeorar el estado. Era un bug latente: con los datos actuales no se activaba. Agregado `tests/test_urban_uses.py`, que no existía.

**Asistente**
- Rubro ambiguo: el contexto del caso decía `{codigo: null, confirmado: true}`. Ahora dice "sin elegir" y lista los candidatos.
- El contexto lleva el resultado de `eligibility` (`tramite.aplica_al_caso`, `condiciones_del_tramite`).
- Aviso fijo antes de la respuesta cuando el rubro no está elegido o la vía no aplica (`CASE_ACTIVITY_NOT_CHOSEN`, `CASE_PROCEDURE_NOT_APPLICABLE`). `gemini-3.5-flash-lite` no respetaba esas reglas solo con el prompt.
- Evaluación (41 preguntas): 100 % con cita válida, 100 % cita la fuente esperada, 0 falsos "sin evidencia", p50/p95 1,9 s / 3,2 s.

**Producción (18/11/2026)**
- Respaldo previo con `supabase db dump`, de esquema y datos, fuera del repo.
- Migración `20261120100000_activity_aliases_cafeteria` aplicada con `db push`.
- 318.046 polígonos cargados en `parcel_geometries` (101 MB; base de 141 a 242 MB de 500), 0 inválidos.


**IA**
- El historial que se reenvía al modelo ya no incluye las marcas `[n]`/`[caso]` de respuestas previas: remitían a los fragmentos de otra pregunta y podían copiarse como citas válidas pero equivocadas.
- Preguntas genéricas ("¿Qué tengo que hacer?", "¿Por dónde empiezo?"): la búsqueda suma el rubro y el trámite del caso solo cuando la pregunta no tiene palabras de tema. Antes daban `no_evidence`.
- El contexto del caso incluye los indicadores urbanísticos activos (catalogado, APH/RH, ensanche, apertura, LEP…) y los títulos de los requisitos del trámite.
- Prompt: las preguntas generales se responden en el orden Tu situación → Trámite → Requisitos → Documentación → Pasos (PDF de TECBA); texto plano, sin markdown.
- Evaluación ampliada a 41 preguntas (2 genéricas y "Hola" fuera de alcance): 100 % con cita válida, 0 falsos "sin evidencia", 8/8 fuera de alcance rechazadas.

**Datos**
- Migración `20261120100000_activity_aliases_cafeteria` (D1): "Cafetería" y "Café" apuntan a 1.5 y a 1.5.3, así que el rubro queda ambiguo y la persona elige. "… para llevar" y "take away" resuelven 1.5.3 (exprés); "… con mesas" y "con consumo en el local" resuelven 1.5 (con plano). Alias provisionales, a validar con Data.
- SMP con **Ñ** (70 parcelas, p. ej. `066-011Ñ-002`): `normalize_smp` los rechazaba, así que esas parcelas no se resolvían por SMP. `parcel_geometry.canonical_smp` ahora usa el mismo parser.
- `scripts/load_parcel_geometries.py`: carga en lote los polígonos oficiales de las parcelas en `parcel_geometries`. Admite GeoJSON, SHP o ZIP, GPKG y CSV con WKT; repara, reproyecta, redondea a ~1 cm, omite SMP repetidos y es idempotente. Así `/territory` sirve el contorno real con `include_geometry: true`. Simplifica a 5 cm por defecto (de 194 a 100 MB con las 318.046 parcelas) y admite `--source-version-id` cuando el archivo es la misma publicación que `parcels`.

## 0.4.0 — 18/11/2026

**Base de datos**
- Historial de migraciones reconciliado con producción: baseline `20261117120000_baseline_production` generado desde producción, migraciones previas archivadas en `supabase/migrations_archive/` y `migration repair` en producción. Detalle en [docs/sql/AUDITORIA_BD.md](docs/sql/AUDITORIA_BD.md).
- `20261118100000_security_hardening` (aplicada en producción): sin privilegios para `anon`/`authenticated` en `public`, RLS asegurado e índices de FK para auditoría y RAG.
- Supabase local en Docker como entorno de pruebas; overlay `SGI_ENV_FILE=.env.local`.

**API**
- Rate limiting por IP y grupo de rutas (`429` + `Retry-After`, CORS también en el 429).
- `/ready` sin detalles del esquema en producción; versión única `0.4.0` en `app/__init__.py`.
- `POST /api/v1/queries` retirado (`410 ENDPOINT_RETIRED`); mensajes específicos para códigos de error que caían en el genérico.

**IA**
- Google Gemini detrás de interfaces `LLMProvider`/`EmbeddingProvider` (`app/integrations/ai/`), con timeouts, backoff, semáforos, logs sin contenido y salida JSON validada.
- Cadena de modelos de chat configurable; 429 (cuota) sin reintentos en el mismo modelo; auditoría de modelo, latencia, tokens e intentos.
- Modelo por defecto `gemini-3.5-flash-lite`; embeddings `gemini-embedding-2` (1024).
- Intérprete de entrada migrado a Gemini. Se retiran Ollama, `QueryService` y el RAG heredado.

**Asistente con RAG**
- `POST /api/v1/assistant`: preguntas de seguimiento sobre una consulta de `/territory`, respondidas solo con el contexto del caso y fragmentos del corpus normativo, con citas `[n]`/`[caso]` validadas en el backend. Estados `ok`, `no_evidence` (sin llamar al LLM), `unsupported` y `unavailable`.
- Migración `20261119100000_rag_corpus_hybrid_search`: `match_document_chunks` (vector + texto completo sin acentos, RRF), `fts`, `metadata` y `content_hash` en fragmentos, `sources.display_code`/`related_source_id` y `query_runs.parent_query_run_id`.
- Corpus en `DATA/corpus/` (12 fuentes oficiales + guía del equipo, 235 fragmentos); `scripts/ingest_corpus.py` idempotente y reanudable.
- Umbral de evidencia por similitud coseno (`RAG_MIN_SIMILARITY = 0.68`, reemplaza a `RAG_MIN_SCORE`), calibrado con la evaluación.
- Evaluación: `tests/rag_eval.jsonl` (38 preguntas) + `scripts/eval_rag.py`. Con flash-lite: recall@8 100 %, 30/31 respuestas con cita válida, 7/7 fuera de alcance como `no_evidence`.
- IA: un 429 de embeddings espera el `retryDelay` indicado por Google; en el chat un 429 nunca se reintenta, y un timeout o 5xx pasa al siguiente modelo o, en el último, se reintenta una sola vez (timeout de 15 s; peor caso 30 s).
- Búsqueda: `match_document_chunks` usa los índices HNSW y GIN (antes, un CTE materializado recorría la tabla); verificado con 20.000 vectores (1,7 ms).
- Protecciones: conversación guardada en el servidor (el historial del cliente se ignora), redacción de datos personales (DNI, CUIT, teléfonos, correos) antes de la IA y de la base, tope diario de respuestas del LLM (`ASSISTANT_DAILY_LLM_LIMIT`), `/ready` informa `assistant_corpus`, la ingesta borra fragmentos de versiones reemplazadas y `RAG_TOP_K` ≤ 10.
- `Dockerfile`: las líneas `ENV` terminaban en `\\` y la imagen no compilaba; se adopta la versión corregida en `main`.
- Caché de geocodificación: guarda el punto PostGIS en `geom` (columna e índice GiST agregados en `main` el 21/10, sin uso hasta ahora).
- Código sin uso eliminado: flujo de auditoría de `/queries` en `QueryRepository`, `parse_use_rule`, `canonical_variant_code` y un método duplicado de `TerritoryFlowService`.
- Rate limiting por usuario detrás del frontend: con `FRONTEND_PROXY_SECRET`, el servidor del frontend informa la IP real en `X-SGI-Client-IP` (sin el secreto, el encabezado se ignora).
- Docs: `COMUNICADO_FRONTEND.md` (migración del chat a `/assistant`) y `RENDER_CONFIGURACION.md`.
- `docs/IA.md`: guía de la capa de IA (funcionamiento, operación, riesgos manejados y pendientes, escalado); `docs/sql/diagnostico.sql` sección D para monitorear el asistente y recalibrar el umbral.

**Calidad y operación**
- CI: el fixture de tests ya no depende de detalles internos de FastAPI/Starlette (fallaba con FastAPI 0.163).
- Tests recuperados y nuevos (contrato HTTP, rate limit, proveedor, intérprete, integración contra Supabase local); `pyproject.toml` (ruff + pytest); workflow de CI.
- `.env.example` nuevo; `render.yaml` actualizado; `docker-compose.yml` eliminado; `.dockerignore` excluye `node_modules`, tests y docs.
- Documentación reorganizada en `README.md` + 5 documentos en `docs/`.

## 0.3.5 — 14/10/2026
- Contrato simple para el frontend y guía de despliegue en Render Free (RAG y Swagger desactivados).
- Dependencias GIS separadas del runtime.
- Escritura de evidencia compatible con esquemas de auditoría antiguos (`reference_key`).

## 0.3.4 — 13/10/2026
- Alias provisional "Cafetería" → actividad 1.5 con confirmación obligatoria.
- Crosswalk de códigos Anexo II → variantes de trámite (`app/core/procedure_codes.py`), sin depender de `activity_procedures`.
- Geometría parcelaria bajo demanda desde una fuente local, con procedencia y `geometry_status`; nunca polígonos sintéticos.
- Advertencias de RUS diferenciadas (tabla ausente, dataset vacío, sin observaciones).

## 0.3.3 — 13/10/2026
- Actividad y dirección se resuelven por separado: una actividad desconocida no impide recuperar el contexto territorial.
- Fallback de SMP para alturas sin puerta oficial (puerta oficial de *reverse geocoding* y luego parcela).

## 0.3.2 — 13/10/2026
- Entrada flexible para `/territory` (alias de campos, opcionales vacíos ignorados).
- `/ready` distingue esquema núcleo de capacidades opcionales; 404 (dirección) vs 502 (proveedor).
- Un fallo de auditoría ya no convierte una resolución calculada en 503.

## 0.3.1 — 13/10/2026
- Validación HTTP endurecida, ejemplos OpenAPI, 422 con pistas por campo sin devolver el valor ingresado; Swagger deshabilitado por defecto.

## 0.3.0 — 13/10/2026
- Primer *vertical slice* determinista de punta a punta: catálogo → USIG → SMP/parcela → normativa → compatibilidad → Anexo II → fuentes → auditoría.

## 0.2.0 — 09/10/2026
- Consolidación de la estructura del backend, fuentes, modelos y acceso a datos territoriales.
