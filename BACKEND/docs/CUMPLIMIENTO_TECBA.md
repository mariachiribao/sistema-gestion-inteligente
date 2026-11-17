# Matriz de cumplimiento TECBA — Backend

Fuente: *Sistema de Gestión Inteligente – TECBA*, secciones 4, 5 y 7, y el plan semanal (hoy, semana ~7).
Estados: ✅ cumple · ⚠️ parcial · ❌ no cumple · 🎨 responsabilidad de frontend.
Corte: 17/11/2026 (v0.3.5/0.3.7, antes de la v0.4.0). Se actualiza al cierre de la v0.4.0.

## 1. Requisitos mínimos para aprobar (sección 5)

| Requisito | Estado | Evidencia | Pendiente |
|---|---|---|---|
| Caso de uso: inicio de una actividad comercial | ✅ | Caso piloto de la cafetería; `POST /api/v1/territory` (`app/api/routes.py:321`) | — |
| Consulta inicial en lenguaje natural | ⚠️ | `query` libre → `extract_address` determinista (`app/services/initial_query.py:42`); el intérprete IA existe, pero está desactivado (`territory_flow.py:142`, `config.py:51`) | Intérprete con Gemini (Fase 3); hoy el frontend usa Groq |
| Interpretación de actividad y ubicación | ✅ | Alias y rubros provisionales con confirmación (`territory_flow.py:468-611`), USIG → SMP → parcela | Mejorar con extracción IA validada |
| ≥ 3 fuentes integradas y relacionadas | ✅ | USIG, Catastro (`parcels`, 318 mil), Código Urbanístico 3.3 (`urban_parcel_rules`, `activity_use_rules`), Res. 96/AGC/25 Anexo II (`activity_tramite_mappings`), fichas de trámite | — |
| Procesamiento (leer/transformar) | ✅ | `scripts/ingest_csv.py`, seeds de Cuadro 3.3 y Anexo II | Ingesta del corpus normativo (Fase 4) |
| Información territorial | ✅ | Barrio, comuna, mixturas y distritos especiales (`app/repositories/territory.py`) | Geometría de parcela (`parcel_geometries` = 0) |
| Mapa interactivo | 🎨 | El backend entrega lat/lon y `/map/parcel/{smp}` (`routes.py:598`) | Polígono propio: opcional |
| Trámites, requisitos, documentación y pasos | ⚠️ | `procedures` (2), requisitos (19), documentos (7), pasos (12) solo para el piloto (`routes.py:717`) | Los pasos del frontend contradicen el corpus (TAD, CAA automático). Ver el COMUNICADO |
| Camino feliz | ⚠️ | El flujo backend está completo; `query_runs` nunca queda en `completed` (ver AUDITORIA_BD §1-8) | Verificar con el smoke |
| IA solo con información de las fuentes integradas | ❌ | RAG desconectado y sin chunks; la IA del frontend usa un prompt con conocimiento normativo pegado a mano | `POST /api/v1/assistant` con RAG y citas validadas (Fase 4) |
| Trazabilidad | ⚠️ | `sources`/`source_versions` en cada respuesta y `query_runs`/`query_evidence` (`territory_flow.py:635-707`) | Trazabilidad de las respuestas de IA (Fase 4) |
| Profundización (preguntas de seguimiento) | ❌ | No hay endpoint con memoria de contexto | `/assistant` con `query_run_id` + `history` (Fase 4) |
| Experiencia de uso | 🎨 | Contrato documentado en `docs/guia_uso_api/API_SIMPLE_v1.md` | — |
| Entregable sin errores críticos | ⚠️ | Sin tests versionados ni CI | Tests + CI (Fase 2) |

## 2. Funcionalidades (sección 4)

| Funcionalidad | Estado | Comentario |
|---|---|---|
| Identificar qué fuente aporta cada parte | ✅ | `source_version_id` por bloque |
| Actualizar o reemplazar fuentes | ⚠️ | El versionado existe (`source_versions.status`); no hay un procedimiento documentado de actualización |
| Recuperar información relevante (IA) | ❌ | Fase 4 |
| Resumir y explicar con IA | ❌ | Fase 4 |
| Evitar presentar como oficial lo no respaldado | ⚠️ | El backend marca provisional/condicional; la IA del frontend inventa valores por defecto (COMUNICADO) |
| Exploración territorial ("¿qué hay en esta zona?") | ⚠️ | `/context/parcel/{smp}`; caso secundario, no obligatorio |

## 3. Requisitos no funcionales y técnicos (sección 7 y checklist)

| Requisito | Estado | Comentario |
|---|---|---|
| Python + FastAPI, PostgreSQL/Supabase + PostGIS | ✅ | |
| IA vía API de un LLM | ❌ | Ollama local no corre en Render → Gemini (Fase 3) |
| Contexto para IA: recuperación + prompts estructurados | ❌ | Fase 4 |
| Trazabilidad: metadatos, origen y fecha | ✅ | `source_versions` (publicación, vigencia, checksum) |
| Seguridad de la base | ⚠️ | RLS activo; quedan privilegios residuales de `anon` (AUDITORIA_BD §1-2) |
| Rate limiting | ❌ | Fase 2 |
| Tests / QA automatizable | ❌ | Fase 2 |
| Despliegue en Render | ✅ | `render.yaml`, `Dockerfile`; faltan las variables nuevas |
| Licencias y planes gratuitos | ✅ | Gemini (plan gratuito) con minimización de datos (Fase 3) |

## 4. Plan semanal (backend)

| Semana | Entregable | Estado |
|---|---|---|
| 2–4 | Camino feliz sin IA, 3 fuentes, metadatos | ✅ (verificar el estado `completed`) |
| 5 | IA: extracción de actividad y ubicación, respuestas contextualizadas, seguimiento básico | ❌ → Fases 3 y 4 |
| 6 | IA integrada en el flujo, trazabilidad básica | ❌ → Fase 4 |
| 7 | Trazabilidad consolidada, respuestas parciales | ⚠️ → Fases 2 y 4 |
