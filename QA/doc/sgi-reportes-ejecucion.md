# REPORTE DE EJECUCIÓN DE PRUEBAS — FLUJO INTEGRADO (SGI)

**Proyecto:** Sistema de Gestión Inteligente — InnovaLab 2C 2026 (Equipo 7)  
**Área:** Quality Assurance (QA)  
**Ciclo de Prueba:** Ciclo 1 — Evaluación de Flujo Integrado (Sprints 1–2 / Corte `v0.3.5`)  
**Fecha de Ejecución:** 28/10/2026  
**Commit Evaluado (`main`):** `f447633` (*Merge pull request #149 from InnovaLab-2C-2026-Equipo-7/frontend*)  
**Planilla de Casos de Referencia:** [`sgi-matriz-casos-prueba.md`](./sgi-matriz-casos-prueba.md)

---

## 1. Resumen Ejecutivo y Métricas del Ciclo

Durante este ciclo se evaluó el comportamiento del **Backend (`v0.3.5`)**, el **Frontend (Next.js + MapLibre)** y el **Flujo Integrado End-to-End** frente a los 27 casos definidos en la Matriz de Casos de Prueba.

* **Estado de Backend (Unitario / Contrato):** Cuenta con **77 pruebas automatizadas aprobadas (`pytest`)**, cubriendo la lógica determinista de geocodificación, cruce SMP, reglas del Código Urbanístico (Cuadro 3.3), mapeo de Anexo II, degradación ante datos incompletos e intérprete de entrada.
* **Estado de Frontend (UI / Componentes):** La interfaz de consulta, el popup de confirmación, el mapa interactivo con locales gastronómicos y la tarjeta de resumen de ubicación funcionan correctamente a nivel visual.
* **Estado del Flujo Integrado (Front ↔ Back):** **Parcialmente bloqueado en integración real**, dado que el servicio [`Consultar.ts`](../../FRONTEND/app/src/features/consulta/services/Consultar.ts) del Frontend aún retorna el fixture estático [`consulta.json`](../../FRONTEND/app/src/features/mapa/fixtures/consulta.json) en lugar de consumir `POST /api/v1/territory`.

### Tabla Resumen de Métricas

| Categoría de Casos | Total Casos | ✅ PASS (Aprobados) | ⚠️ PASS PARCIAL (Solo Back o UI Mock) | ❌ FAIL (Fallados en UI Integrada) | ⏸️ BLOCKED (Pendiente conexión API / BD remota) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **A. Casos Positivos (Camino Feliz)** | 8 | 3 | 3 | 2 | 0 |
| **B. Casos Negativos y Errores** | 6 | 2 | 3 | 1 | 0 |
| **C. Direcciones Inválidas / Fuera de Alcance** | 6 | 0 | 4 | 1 | 1 |
| **D. Datos Incompletos / Parciales** | 7 | 1 | 5 | 0 | 1 |
| **TOTAL GENERAL** | **27** | **6 (22.2%)** | **15 (55.6%)** | **4 (14.8%)** | **2 (7.4%)** |

---

## 2. Planilla de Ejecución por Caso de Prueba

| ID Caso | Categoría | Escenario Evaluado | Estado Back (API) | Estado Front (UI) | Resultado Integrado E2E | Observaciones / Evidencia de Ejecución | Defecto Asociado |
| :--- | :--- | :--- | :---: | :---: | :---: | :--- | :---: |
| **CP-POS-01** | Positivo | Camino feliz completo (*"Cafetería en Av. Corrientes 2500"*) | ✅ PASS | ⚠️ MOCK | ⚠️ **PASS PARCIAL** | El flujo visual completo funciona en UI y el flujo determinista funciona en Backend, pero `Consultar.ts` usa el JSON local fijo en vez de llamar a `POST /api/v1/territory`. | `BUG-01` |
| **CP-POS-02** | Positivo | Botón rápido *"Ver un ejemplo"* en formulario inicial | N/A | ✅ PASS | ✅ **PASS** | En `Formulario.tsx` el botón carga `"habilitar cafeteria en Av corrientes 2500"` y habilita el botón **Consultar** correctamente. | — |
| **CP-POS-03** | Positivo | Confirmación y edición en `PopUpConfirm` | N/A | ✅ PASS | ✅ **PASS** | El modal aparece al consultar, permite **Editar** (limpia estado `pendiente`) o **Confirmar** (pasa a vista `MainStarted` y actualiza coordenadas del mapa). | — |
| **CP-POS-04** | Positivo | Resumen de ubicación, plancheta, mixtura y link Ciudad 3D | ✅ PASS | ✅ PASS | ⚠️ **PASS PARCIAL** | `ConsultaCard.tsx` renderiza compatibilidad, Plancheta 12, Mixtura 4, Rubro `1.5` y link a Ciudad 3D, pero toma los datos del fixture `consulta.json`. | `BUG-01` |
| **CP-POS-05** | Positivo | Mapa interactivo MapLibre + radio + locales gastronómicos | ✅ PASS | ✅ PASS | ✅ **PASS** | `MapLoader.tsx` y `UseGastronomicPlaces.ts` centran el mapa en `lat/lng`, dibujan el radio de 100 m y muestran popups interactivos de locales gastronómicos reales. | — |
| **CP-POS-06** | Positivo | Orientación de trámite Habilitación Exprés ($\le 200\text{ m}^2$) | ✅ PASS | ❌ FAIL | ❌ **FAIL** | El seed `20261013_tramite_habilitacion_piloto.sql` y la API devuelven requisitos/pasos, pero `ResumeCase.tsx` en Frontend solo muestra 4 tarjetas con texto estático (`"1 principal"`, `"4 datos base"`, `"5 pasos"`) sin listar el contenido. | `BUG-02` |
| **CP-POS-07** | Positivo | Orientación de trámite Habilitación General ($> 200\text{ m}^2$) | ✅ PASS | ❌ FAIL | ❌ **FAIL** | El Frontend no permite ingresar ni diferenciar visualmente el detalle de pasos/documentación entre $\le 200\text{ m}^2$ y $> 200\text{ m}^2$. | `BUG-02` |
| **CP-POS-08** | Positivo | Visualización de trazabilidad de las fuentes oficiales | ✅ PASS | ❌ FAIL | ❌ **FAIL** | El Backend devuelve el array `sources` con versión, URL y checksum, pero la interfaz de resultados en Frontend aún no tiene el componente para listar las fuentes utilizadas. | `BUG-04` |
| **CP-NEG-01** | Negativo | Envío de consulta vacía o solo con espacios | ✅ PASS | ✅ PASS | ✅ **PASS** | En `Formulario.tsx` el botón está deshabilitado con `!texto.trim()` y `consulta-provider.tsx` valida string vacío. En Backend devuelve `422 INPUT_REQUIRED`. | — |
| **CP-NEG-02** | Negativo | Actividad inexistente o fuera del alcance comercial | ✅ PASS | ❌ FAIL | ❌ **FAIL** | El Backend devuelve `needs_activity` (`ACTIVITY_UNKNOWN`), pero el Frontend (al usar el mock `Consultar.ts`) acepta cualquier texto y muestra igualmente *"Cafetería en Av. Corrientes 2500"*. | `BUG-01`, `BUG-03` |
| **CP-NEG-03** | Negativo | Actividad ambigua o coloquial que requiere confirmación | ✅ PASS | ⚠️ MOCK | ⚠️ **PASS PARCIAL** | El Backend devuelve `needs_activity_confirmation` con candidatos. En Frontend existe `PopUpConfirm`, pero aún no consume la lista dinámica de candidatos de la API. | `BUG-01` |
| **CP-NEG-04** | Negativo | Simulación de caída de proveedor / error de servidor | ✅ PASS | ✅ PASS | ✅ **PASS** | En UI, al ingresar la palabra `"error"`, `Consultar.ts` dispara excepción y `Formulario.tsx` renderiza la alerta roja correctamente. En Backend responde `502`. | — |
| **CP-NEG-05** | Negativo | Intento de *Prompt Injection* en consulta natural | ✅ PASS | N/A | ⚠️ **PASS PARCIAL** | Verificado en pruebas unitarias de `test_input_interpreter.py`: el intérprete rechaza candidatos sin evidencia literal y nunca altera reglas deterministas. | — |
| **CP-NEG-06** | Negativo | Caída de `Ollama` con *fallback* determinista | ✅ PASS | N/A | ⚠️ **PASS PARCIAL** | Verificado en Backend: si Ollama no responde, continúa por vía determinista y agrega warning `AI_INPUT_INTERPRETER_UNAVAILABLE`. | — |
| **CP-DIR-01** | Dirección | Dirección calle/altura inexistente en CABA | ✅ PASS | ❌ FAIL | ❌ **FAIL** | El Backend devuelve `404 ADDRESS_NOT_FOUND`. Sin embargo, en el Frontend cualquier dirección inexistente ingresada muestra como exitosa `Av. Corrientes 2500` por el mock. | `BUG-03` |
| **CP-DIR-02** | Dirección | Dirección fuera de CABA (otra jurisdicción) | ✅ PASS | ❌ FAIL | ⚠️ **PASS PARCIAL** | Controlado en Backend (`ADDRESS_OUTSIDE_CABA` / `404`). Pendiente que el Frontend consuma la API para mostrar el error real al usuario. | `BUG-01`, `BUG-03` |
| **CP-DIR-03** | Dirección | Dirección sin altura o con menos de 3 caracteres | ✅ PASS | ❌ FAIL | ⚠️ **PASS PARCIAL** | El validador de `routes.py` exige mínimo 3 caracteres y patrón calle+altura (`needs_address` / `422`). No reflejado aún en UI por falta de conexión API. | `BUG-01` |
| **CP-DIR-04** | Dirección | Consulta con actividad válida pero sin dirección | ✅ PASS | ❌ FAIL | ⚠️ **PASS PARCIAL** | Backend devuelve `status: "needs_address"` conservando la actividad. Falta manejo de ese estado en `consulta-provider.tsx`. | `BUG-01` |
| **CP-DIR-05** | Dirección | Dirección válida en USIG pero sin parcela en BD (`PARCEL_NOT_RESOLVED`) | ✅ PASS | N/A | ⚠️ **PASS PARCIAL** | Cubierto en `test_territory_flow.py`: devuelve `200`, `status: "partial"`, coordenadas válidas y warning `PARCEL_NOT_RESOLVED`. | — |
| **CP-DIR-06** | Dirección | Coordenadas en límite ambiguo entre parcelas | ✅ PASS | N/A | ⏸️ **BLOCKED** | Lógica implementada en repositorio PostGIS (`confirmation_required=true` si distancia $< 35\text{ m}$). Pendiente prueba sobre base PostGIS remota en staging. | `BUG-05` |
| **CP-INC-01** | Incompletitud | Parcela sin reglas en `urban_parcel_rules` | ✅ PASS | ❌ FAIL | ⚠️ **PASS PARCIAL** | Backend devuelve `urbanism.status: "unavailable"` e `insufficient_data`. Atención en Frontend: `ConsultaCard.tsx` usa un booleano simple `actividadCompatible ? ... : ...` que mostraría *"No es compatible"* en vez de *"Datos insuficientes"*. | `BUG-01` |
| **CP-INC-02** | Incompletitud | Parcela con arreglo `mixturas = []` | ✅ PASS | N/A | ⚠️ **PASS PARCIAL** | Backend trata `[]` como dato ausente (`insufficient_data`) y nunca como compatibilidad positiva. | — |
| **CP-INC-03** | Incompletitud | Regla condicional sin `surface_m2` informada | ✅ PASS | N/A | ⚠️ **PASS PARCIAL** | Backend devuelve estado `conditional` y expone las condiciones de superficie del Cuadro 3.3. | — |
| **CP-INC-04** | Incompletitud | Actividad sin mapeo automático en Anexo II (30 casos) | ✅ PASS | N/A | ⚠️ **PASS PARCIAL** | Backend reporta estado en revisión sin inventar tipo de trámite por defecto. | — |
| **CP-INC-05** | Incompletitud | Trámite clasificado pero sin pasos detallados en BD | ✅ PASS | N/A | ⚠️ **PASS PARCIAL** | Backend devuelve `procedures.status: "not_loaded"` y warning `PROCEDURE_DETAILS_NOT_LOADED`. | — |
| **CP-INC-06** | Incompletitud | Parcela sin geometría poligonal (`geometry = null`) | ✅ PASS | ✅ PASS | ✅ **PASS** | El Backend devuelve `geometry: null` con fallback a coordenadas `lat/lng`, y el mapa MapLibre del Frontend funciona usando únicamente `lat/lng` sin requerir polígono. | — |
| **CP-INC-07** | Incompletitud | Ausencia de tablas opcionales / Auditoría en BD remota | ⚠️ PARCIAL | N/A | ⏸️ **BLOCKED** | Pendiente ejecutar `scripts/check_db.py` y `scripts/smoke_territory.py` contra la instancia remota de Supabase tras aplicar `20261013150000_repair_query_audit_schema.sql`. | `BUG-05` |

---

## 3. Planilla de Defectos y Brechas Detectadas (Bug Log)

| ID Defecto | Severidad | Prioridad | Área Responsable | Título / Descripción del Hallazgo | Archivo / Ubicación | Estado |
| :--- | :---: | :---: | :---: | :--- | :--- | :---: |
| **BUG-01** | **Alta (S1)** | **P0** | Frontend / Integración | **Servicio de consulta desconectado del Backend:** La función `consultar()` simula un retardo de `700ms` y retorna siempre el JSON estático `consulta.json` en lugar de realizar una petición `fetch` a `POST /api/v1/territory`. | `FRONTEND/app/src/features/consulta/services/Consultar.ts` | 🔴 Abierto |
| **BUG-02** | **Alta (S1)** | **P0** | Frontend | **Resumen de trámites, requisitos, documentación y pasos harcodeado:** El componente `ResumeCase` muestra únicamente 4 tarjetas con contadores fijos (`"1 principal"`, `"4 datos base"`, `"2 base + adicionales"`, `"5 pasos"`) sin renderizar el listado detallado de requisitos, documentación y pasos a seguir del trámite. | `FRONTEND/app/src/components/resumeCase/ResumeCase.tsx` | 🔴 Abierto |
| **BUG-03** | **Media (S2)** | **P0** | Frontend | **Falso positivo ante entradas inválidas y manejo ternario de compatibilidad:** Debido al uso del fixture fijo, cualquier dirección inexistente o rubro inválido ingresado por el usuario muestra los datos de `Av. Corrientes 2500`. Además, `ConsultaCard.tsx` evalúa un booleano `actividadCompatible`, por lo que no distingue entre *"No compatible"* y *"Datos insuficientes / Condicional"*. | `FRONTEND/app/src/components/resumeCase/components/ConsultaCard.tsx` | 🔴 Abierto |
| **BUG-04** | **Media (S2)** | **P1** | Frontend / UX | **Falta visualización de trazabilidad de fuentes oficiales:** Aunque el Backend envía las fuentes oficiales utilizadas (`sources` con versión y URL), la pantalla de resultados del Frontend aún no muestra el listado de fuentes que respaldan la orientación (requisito mínimo de aprobación del MVP). | `FRONTEND/app/src/components/mainStarted/MainStarted.tsx` | 🔴 Abierto |
| **BUG-05** | **Media (S2)** | **P1** | Backend / Infraestructura | **Verificación pendiente de migración de auditoría y smoke test en Supabase/Render remoto:** En la última prueba registrada sobre base remota, la auditoría devolvió `stored_partial` (`QUERY_AUDIT_SCHEMA_LEGACY`). Se creó la migración `20261013150000_repair_query_audit_schema.sql`, pero resta aplicarla en el entorno remoto y correr `smoke_territory.py`. | `BACKEND/supabase/migrations/20261013150000_repair_query_audit_schema.sql` | 🟡 En verificación |

---

## 4. Conclusión y Criterio de Salida de QA para el Cierre del Sprint 2

1. **Backend:** Cumple con las validaciones de contrato, manejo de errores (`404`, `422`, `502`, `503`), degradación parcial (`partial`, `needs_activity`, `needs_address`, `needs_activity_confirmation`) y reglas de no inventar compatibilidad ante falta de datos. Solo resta confirmar el *smoke test* contra el entorno remoto (`BUG-05`).
2. **Frontend e Integración:** Para alcanzar el entregable de la **Semana 4 del PDF (*"Camino feliz funcional sin IA"* y *"Testing completo del camino feliz"*)**, es indispensable resolver `BUG-01`, `BUG-02`, `BUG-03` y `BUG-04` conectando `Consultar.ts` con `POST /api/v1/territory` y mostrando en pantalla los pasos/requisitos y las fuentes oficiales devueltas por el Backend.
