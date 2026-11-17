# Estado del backend, cumplimiento TECBA y pendientes

**Corte:** 17/11/2026 · semana ~7 del plan TECBA · versión 0.4.0 (en curso). Este documento se actualiza al cerrar cada fase.
Historial de versiones → [`../CHANGELOG.md`](../CHANGELOG.md).

---

## 1. Resumen

- **Funciona:** el flujo determinista completo (`POST /territory`) con el caso piloto *cafetería en Corrientes 2500* resuelto y auditado; 3+ fuentes integradas; base de producción reconciliada y endurecida; tests y CI; rate limiting; IA (Gemini) integrada como intérprete de entrada opcional.
- **En construcción (Fase 4):** asistente `POST /api/v1/assistant` con RAG sobre el corpus normativo (preguntas de seguimiento con fuentes citadas). Es lo que falta para cumplir los requisitos de IA de TECBA (semanas 5–8).
- **Bloqueos externos:** el frontend todavía usa Groq con conocimiento normativo escrito a mano y pasos que contradicen el corpus (ver comunicado al frontend, Fase 5).

## 2. Cumplimiento de requisitos TECBA (MVP)

Estados: ✅ cumple · ⚠️ parcial · ❌ no cumple · 🎨 responsabilidad del frontend.

| Requisito | Estado | Evidencia / pendiente |
|---|---|---|
| Caso de uso: inicio de actividad comercial | ✅ | Caso piloto cafetería; `POST /api/v1/territory`. |
| Consulta en lenguaje natural | ⚠️ | `query` libre con extracción determinista + intérprete Gemini opcional (`AI_INPUT_INTERPRETER_ENABLED`). Falta activarlo en staging y que el frontend deje Groq. |
| Interpretación de actividad y ubicación | ✅ | Catálogo/alias con confirmación; USIG → SMP → parcela. |
| ≥ 3 fuentes integradas y relacionadas | ✅ | USIG, Catastro/Parcelas, Código Urbanístico + Cuadro 3.3, Res. 96/AGC/25 Anexo II, fichas de trámite. |
| Procesamiento de fuentes | ✅ | Cuadro 3.3, Anexo II, parcelas y reglas cargados; corpus normativo en Fase 4. |
| Información territorial | ✅ | Barrio, comuna, mixturas, distritos especiales, datos útiles USIG. |
| Mapa interactivo | 🎨 | El backend da coordenadas, `usig_map_url` y GeoJSON cuando hay fuente geométrica. |
| Trámites, requisitos, documentación y pasos | ⚠️ | Cargados solo para el piloto; revisar que coincidan con el corpus (§4, D1). |
| Camino feliz completo | ✅ | Smoke `resolved` + `stored` contra la base local con datos de producción. |
| IA solo con información de las fuentes integradas | ❌→Fase 4 | `/assistant` con RAG, citas validadas y `no_evidence` sin LLM. |
| Trazabilidad | ⚠️ | `sources` por bloque y auditoría en `query_runs`/`query_evidence`; falta la de las respuestas de IA (Fase 4). |
| Preguntas de seguimiento | ❌→Fase 4 | `/assistant` con `query_run_id` + historial. |
| Experiencia de uso | 🎨 | Contrato en [API.md](API.md). |
| Entregable sin errores críticos | ⚠️ | Tests + CI; falta QA de punta a punta con el frontend integrado. |

Requisitos técnicos: Python + FastAPI ✅ · PostgreSQL/Supabase + PostGIS ✅ · IA por API de un LLM ✅ (Gemini) · contexto por recuperación + prompts estructurados ❌→Fase 4 · metadatos de fuente, origen y fecha ✅ · hosting backend en Render ✅.

Plan semanal (backend): semanas 2–4 (camino feliz sin IA, 3 fuentes, metadatos) ✅ · semana 5 (IA: extracción, respuestas contextualizadas, seguimiento) ⚠️ extracción hecha, resto en Fase 4 · semana 6 (IA integrada) ❌→Fase 4 · semana 7 (trazabilidad consolidada) ⚠️.

## 3. Plan v0.4.0 (fases)

| Fase | Contenido | Estado |
|---|---|---|
| 0 | Diagnóstico: auditoría de código, base de producción, configuración y TECBA | ✅ |
| 1 | Reconciliación del historial de migraciones (baseline + `migration repair`) y Supabase local | ✅ (producción reparada) |
| 2 | Endurecimiento de privilegios, tests + CI, rate limit, limpieza de API | ✅ (migración aplicada en producción) |
| 3 | Gemini detrás de interfaces, cadena de modelos, retiro de Ollama | ✅ |
| — | Reorganización del directorio y la documentación | ✅ |
| 4 | RAG: migración de búsqueda híbrida, fuentes del corpus, ingesta, `/assistant`, evaluación (flash-lite completo + muestra con 3.8-flash) | ⏳ próxima |
| 5 | Comunicado al frontend | ⏳ |
| 6 | Cierre: estado final, pasos en Render, PR backend → main | ⏳ |

## 4. Pendientes y deuda conocida

**Datos**
- **D1.** El procedimiento cargado para el piloto se presenta como "trámite general… requiere evaluación técnica profesional", mientras que el corpus (F-05, F-09, F-12) indica habilitación **exprés** en TAD con CAA automático para este caso. Revisar con Data/QA y corregir por migración.
- **D2.** 30 actividades sin correspondencia automática en el Anexo II y 2 condicionales: requieren revisión normativa; nunca se les asigna un tipo por defecto.
- **D3.** 152 parcelas sin regla urbanística; 233 SMP del CSV del Código Urbanístico sin parcela local (reportar, no vincular por proximidad).
- **D4.** `activity_procedures` y `procedure_rules` vacías; detalle de trámites solo para el piloto.
- **D5.** Sin fuente de geometría parcelaria configurada en Render (marcador sin polígono). Opción a evaluar: capa WMS/WFS de IDECABA (verificar `GetCapabilities`, licencia y CORS).
- **D6.** RUS (`land_use_observations`) vacío: fuera del alcance actual, no bloquea.

**Técnicos**
- **T1.** Confirmar `TRUSTED_PROXY_HOPS=1` en Render tras el próximo deploy.
- **T2.** Quitar `public` de *Exposed schemas* en el panel de Supabase.
- **T3.** QA manual pendiente de automatizar ([OPERACION.md §6](OPERACION.md#6-pruebas-y-qa)).
- **T4.** Ítems de [SEGURIDAD.md §4](SEGURIDAD.md#4-antes-de-abrir-al-público-checklist) antes de abrir al público (autenticación, retención, plan de Gemini, monitoreo).
- **T5.** `pip-audit` y lockfile de dependencias.

**Decisiones abiertas**
- Usar `gemini-3.8-flash` para algo (p. ej. preguntas complejas) o descartarlo: se decide con la evaluación de la Fase 4.
- Dimensión de embeddings 1024 (actual) o 1536 (recomendada por Google): se decide con la evaluación.

## 5. Límites del MVP (por diseño)

No resuelve cualquier actividad ni todos los trámites de la Ciudad; no reemplaza a las fuentes oficiales ni emite autorizaciones; la compatibilidad es orientativa; los datos tienen fechas de corte visibles en `sources`.
