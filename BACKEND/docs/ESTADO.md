# Estado del backend, cumplimiento TECBA y pendientes

**Corte:** 18/11/2026 · semana ~7 del plan TECBA · versión 0.4.0. Este documento se actualiza al cerrar cada fase.
Historial de versiones → [`../CHANGELOG.md`](../CHANGELOG.md).

---

## 1. Resumen

> **0.6.0 (25/11/2026, en desarrollo): caso único y tramitación asistida.** El panel cambia con el chat (`case_fields`, `changes`, `case_requirements`, costo con fuente, datos del local declarados) y hay un expediente simulado del trámite exprés 1.5.3 con documentos del kit de muestra, lectura con IA y reglas deterministas con fuente ([EXPEDIENTE.md](api/EXPEDIENTE.md)). Pendiente: aplicar las migraciones `20261125100000` y `20261125110000` (probar primero en Supabase local) y el recorrido de punta a punta con la base.

> **0.5.0 (23/11/2026): chat conversacional** (`POST /api/v1/chat`, [CHAT.md](api/CHAT.md)). La IA conduce la conversación sobre un estado determinista; el resultado del caso sigue siendo el de `/territory` y las preguntas van al asistente con citas. Cubre el requisito TECBA "consulta en lenguaje natural… con confirmación si es ambiguo" dentro de una sola conversación. Evaluación con Gemini real 20/20 turnos; integración local 8/8. IA de respaldo `gemini-3.1-flash-lite` con tope propio. Detalle en el [CHANGELOG](../CHANGELOG.md).

- **Funciona en producción** (`sgi-backend-8lhj.onrender.com`, 0.4.0, verificado el 18/11/2026):
  - el flujo determinista completo (`POST /territory`);
  - el **asistente con RAG** (`POST /assistant`): responde solo con fuentes citadas y validadas, rechaza lo que está fuera de alcance y audita cada pregunta;
  - 3+ fuentes integradas y un corpus normativo de 12 fuentes oficiales más la guía del equipo;
  - base de producción reconciliada y endurecida;
  - tests, CI y rate limiting (también por usuario detrás del frontend).
- **Falta para que llegue a los usuarios:**
  - configurar el servicio que usa el frontend (`sistema-gestion-inteligente.onrender.com`, todavía 0.3.7) según [RENDER_CONFIGURACION.md](RENDER_CONFIGURACION.md);
  - que el frontend reemplace Groq por `/assistant` ([COMUNICADO_FRONTEND.md](COMUNICADO_FRONTEND.md)).

### Producción vs. local (cierre, 18/11/2026)

| Verificación | Producción | Local |
|---|---|---|
| Migraciones | `20261117120000`, `20261118100000`, `20261119100000` | idénticas (`db push --dry-run`: *up to date*) |
| Parcelas / reglas urbanísticas | 318.046 / 317.894 | 318.046 / 317.894 |
| Actividades / reglas de uso / trámite por actividad | 325 / 1.300 / 325 | igual |
| Fuentes / fragmentos del corpus con embedding | 26 / 235 de 235 | 26 / 235 de 235 |
| Privilegios de `anon`/`authenticated` en `public` | 0 | 0 |
| Security Advisor | solo `rls_enabled_no_policy` (INFO, intencional) | — |
| Performance Advisor | INFO: 24 FK sin índice (tablas chicas o `source_version_id`) y 17 índices sin uso (poco tráfico); sin acción | — |
| Tamaño de la base | 141 MB de 500 MB | — |
| Asistente en uso real | 4 preguntas (3 `ok`, 1 `no_evidence`) | evaluación: recall@8 100 %, 0 % falsos `no_evidence` |

Respaldos previos a cada cambio en producción: `F:\SGI_backups\2026-11-17\`, `F:\SGI_backups\2026-11-18-hardening\`, `F:\SGI_backups\2026-11-18-rag\`.

## 2. Cumplimiento de requisitos TECBA (MVP)

Estados: ✅ cumple · ⚠️ parcial · ❌ no cumple · 🎨 responsabilidad del frontend.

| Requisito | Estado | Evidencia / pendiente |
|---|---|---|
| Caso de uso: inicio de actividad comercial | ✅ | Caso piloto cafetería; `POST /api/v1/territory`. |
| Consulta en lenguaje natural | ⚠️ | `query` libre con extracción determinista + intérprete Gemini opcional (`AI_INPUT_INTERPRETER_ENABLED`). Falta activarlo en staging y que el frontend deje Groq. |
| Interpretación de actividad y ubicación | ✅ | Catálogo/alias con confirmación; USIG → SMP → parcela. |
| ≥ 3 fuentes integradas y relacionadas | ✅ | USIG, Catastro/Parcelas, Código Urbanístico + Cuadro 3.3, Res. 96/AGC/25 Anexo II, fichas de trámite y corpus normativo (12 fuentes). |
| Procesamiento de fuentes | ✅ | Cuadro 3.3, Anexo II, parcelas y reglas cargados; corpus normativo fragmentado y embebido (`ingest_corpus.py`). |
| Información territorial | ✅ | Barrio, comuna, mixturas, distritos especiales, datos útiles USIG. |
| Mapa interactivo | 🎨 | El backend da coordenadas, `usig_map_url` y GeoJSON cuando hay fuente geométrica. |
| Trámites, requisitos, documentación y pasos | ⚠️ | Estructurados solo para el piloto (ver D1); el asistente cubre requisitos y pasos desde el corpus, con citas. |
| Camino feliz completo | ✅ | Smoke `resolved` + `stored`; asistente sobre el mismo caso. |
| IA solo con información de las fuentes integradas | ✅ | `/assistant`: solo contexto del caso + fragmentos citados; citas validadas en el backend; `no_evidence` sin llamar al LLM. Producción pendiente de promoción. |
| Trazabilidad | ✅ | `sources` por bloque; `query_runs`/`query_evidence` para la consulta y para cada pregunta (modelo, latencia, tokens, fragmentos citados). |
| Preguntas de seguimiento | ✅ | `/assistant` con `query_run_id`; la conversación se guarda en el servidor. |
| Experiencia de uso | 🎨 | Contratos y ejemplos reales en [API.md](api/API.md). |
| Entregable sin errores críticos | ⚠️ | Tests + CI + evaluación del asistente; falta QA de punta a punta con el frontend integrado. |

Requisitos técnicos: Python + FastAPI ✅ · PostgreSQL/Supabase + PostGIS ✅ · IA por API de un LLM ✅ (Gemini) · contexto por recuperación + prompts estructurados ✅ · metadatos de fuente, origen y fecha ✅ · hosting backend en Render ✅.

Plan semanal (backend): semanas 2–4 ✅ · semanas 5–6 (IA, seguimiento, referencias visibles) ✅ · semana 7 (trazabilidad consolidada) ✅ · semana 8 (consultas ambiguas o fuera de alcance, restricciones anti-alucinación) ✅. Pendiente: el deploy del código en Render y la integración del frontend.

## 3. Calidad del asistente (evaluación)

`scripts/eval_rag.py` sobre `tests/rag_eval.jsonl` (41 preguntas: 31 en alcance, 2 genéricas tipo "¿Qué tengo que hacer?", 8 fuera de alcance), contra Supabase local con el corpus ingerido y el caso 1.5.3 (Corrientes 2500, 40 m²). 19/11/2026, con el formato de respuesta (regla 8), los indicadores y requisitos en el contexto, y la búsqueda ampliada para preguntas genéricas.

| Métrica | `gemini-3.5-flash-lite` 19/11 (41) | 18/11 (38) | `gemini-3.8-flash` (muestra de 6) |
|---|---:|---:|---:|
| recall@8 (fragmento esperado entre los recuperados) | **100 %** | 100 % | 100 % |
| Respondidas con cita válida (en alcance) | **100 %** (33/33) | 96,8 % (1 timeout) | 0 % (504 a los ~28 s y luego cuota diaria agotada) |
| Citan la fuente esperada (de las respondidas) | **97 %** (q04 respondió bien "miBA nivel 3" citando otra fuente que lo dice) | 100 % | — |
| Falsos "sin evidencia" (en alcance) | **0 %** | 0 % | 0 % |
| Preguntas genéricas ("¿Qué tengo que hacer?", "¿Por dónde empiezo?") | **2/2 `ok`**, con la estructura Tu situación → Trámite → Requisitos → Documentación → Pasos | (antes: `no_evidence`) | — |
| Fuera de alcance → `no_evidence` | **100 %** (8/8) | 100 % (7/7) | — |
| Fuera de alcance sin llamar al LLM | 87,5 % (7/8; "licencia de conducir" la frenó el prompt) | 85,7 % | — |
| Respuestas retenidas por falta de citas / citas inválidas | 0 / 0 | 0 / 0 | — |
| Respuestas con markdown (`**`, `#`) | 0 | — | — |
| Latencia p50 / p95 | **2,7 s / 5,9 s** | 2,1 s / 7,6 s | — |

Similitud del mejor fragmento: en alcance 0,698–0,878 (p10 0,743); genéricas 0,783–0,785; fuera de alcance 0,511–0,694. Umbral `RAG_MIN_SIMILARITY = 0.68`. La revisión manual de las respuestas no encontró afirmaciones sin respaldo: habilitación exprés en TAD, condición de ≤ 200 m², carnet de 3 años, 30 días para responder observaciones, trámite exprés gratuito, inspección posterior.

**Decisiones cerradas con estos datos:** chat con `gemini-3.5-flash-lite`; `gemini-3.8-flash` descartado en el plan gratuito (se puede sumar a la cadena con un plan pago); embeddings de 1024 dimensiones (no hace falta 1536).

## 4. Plan v0.4.0 (fases)

| Fase | Contenido | Estado |
|---|---|---|
| 0 | Diagnóstico: código, base de producción, configuración, TECBA | ✅ |
| 1 | Reconciliación del historial de migraciones y Supabase local | ✅ (producción reparada) |
| 2 | Privilegios, tests + CI, rate limit, limpieza de API | ✅ (migración en producción) |
| 3 | Gemini detrás de interfaces, cadena de modelos, retiro de Ollama | ✅ |
| — | Reorganización del directorio y la documentación; arreglo del CI | ✅ |
| 4 | RAG: migración híbrida, fuentes del corpus, ingesta, `/assistant`, evaluación y protecciones (tope diario, redacción, conversación en el servidor, índices) | ✅ (migración y corpus en producción) |
| 5 | Comunicado al frontend ([COMUNICADO_FRONTEND.md](COMUNICADO_FRONTEND.md)) y guía de Render ([RENDER_CONFIGURACION.md](RENDER_CONFIGURACION.md)) | ✅ (pendiente: que Frontend lo implemente) |
| 6 | Cierre: estado final, pasos en Render, PR backend → main | ✅ |

## 5. Pendientes y deuda conocida

**Datos**
- **D1. "Cafetería": consumo en el local (1.5) o para llevar (1.5.3).** Resuelto con la migración `20261120100000_activity_aliases_cafeteria`, aplicada en producción el 18/11. Falta que Data valide los alias. "Cafetería" y "Café" solos devuelven `activity.status = "ambiguous"` con los candidatos 1.5 y 1.5.3. "Cafetería para llevar" o "café take away" resuelven 1.5.3 (DDRR exprés, con su detalle de 11 requisitos y 6 pasos). "Cafetería con mesas" resuelve 1.5 (DDRR con plano). El frontend tiene que mostrar la elección y reenviar con `activity_code` ([COMUNICADO_FRONTEND §11](COMUNICADO_FRONTEND.md#11-rubro-ambiguo-cafetería)). QA: el fixture `caso_piloto.json` espera "Rubro 1.5" en la UI y hay que actualizarlo.
- **D2.** 30 actividades sin correspondencia automática en el Anexo II y 2 condicionales: requieren revisión normativa.
- **D3.** 152 parcelas sin regla urbanística; 233 SMP del CSV del Código Urbanístico sin parcela local.
- **D4.** `activity_procedures` y `procedure_rules` vacías; detalle de trámites estructurado solo para el piloto (el asistente cubre el resto desde el corpus).
- **D5. Polígonos de parcela.** Cargados en local y en producción (18/11): 318.046/318.046, ~100 MB, en `parcel_geometries` ([ARQUITECTURA §5.5](ARQUITECTURA.md#55-geometría-parcelaria) explica por qué esa tabla). Falta que el frontend envíe `include_geometry: true` y deje de dibujar el rectángulo ([COMUNICADO_FRONTEND §10](COMUNICADO_FRONTEND.md#10-polígono-de-la-parcela-en-el-mapa)).
- **D6.** RUS (`land_use_observations`) vacío: fuera del alcance actual.
- **D7.** El corpus cubre la cafetería para llevar; preguntas de otros rubros se responden con las normas generales o como `no_evidence`.

**Técnicos**
- **T0.** El servicio `sistema-gestion-inteligente.onrender.com` (el que usa el frontend) sigue en 0.3.7: corregir su configuración según [RENDER_CONFIGURACION.md](RENDER_CONFIGURACION.md) y eliminar el servicio de prueba `sgi-backend-8lhj` (que ya corre la 0.4.0 y fue verificado el 18/11 con `/territory` y `/assistant`).
- **T0b.** Límite por usuario detrás del frontend: implementado (`FRONTEND_PROXY_SECRET` + `X-SGI-Client-IP`). Falta generar el secreto, cargarlo en Render y en Cloudflare, y que Frontend envíe los encabezados ([COMUNICADO_FRONTEND.md §5](COMUNICADO_FRONTEND.md#5-límite-de-uso-por-usuario-opcional-recomendado)).
- **T0c.** Frontend: rotar `GROQ_TOKEN`/`OVERPASS_TOKEN` (publicados en `.open-next/`) e integrar `/assistant` ([COMUNICADO_FRONTEND.md](COMUNICADO_FRONTEND.md)).
- **T1.** Confirmar `TRUSTED_PROXY_HOPS=1` en Render tras el próximo deploy.
- **T2.** Quitar `public` de *Exposed schemas* en el panel de Supabase.
- **T3.** QA manual pendiente de automatizar ([OPERACION.md §6](OPERACION.md#6-pruebas-y-qa)).
- **T4.** Ítems de [SEGURIDAD.md §4](api/SEGURIDAD.md#4-antes-de-abrir-al-público-checklist) antes de abrir al público (autenticación, retención, plan de Gemini, monitoreo).
- **T5.** Fijar versiones de dependencias (lockfile) y `pip-audit`. El fallo de CI del 18/11 vino de esa deriva: CI instaló FastAPI 0.163 y el entorno local tenía 0.142.

## 6. Límites del MVP (por diseño)

No resuelve cualquier actividad ni todos los trámites de la Ciudad; no reemplaza a las fuentes oficiales ni emite autorizaciones; la compatibilidad y el asistente son orientativos; los datos tienen fechas de corte visibles en `sources`.
