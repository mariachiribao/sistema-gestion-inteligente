# Documentación Técnica del Frontend — Tadia

Este documento describe la arquitectura, estructura de directorios, flujos principales, manejo de estado, contratos de datos e integraciones externas de la aplicación web **Tadia** (Sistema de Gestión Inteligente — GCBA / Habilitación de Actividad Económica). Está enfocada en la estructura productiva real de `app/` y `features/` (excluyendo los componentes de prueba bajo `components/`).

## 1. Resumen Arquitectónico

El proyecto está desarrollado sobre **Next.js (App Router)** con **TypeScript** y sigue una arquitectura modular basada en características (*Feature-Based Architecture*).

### Pilares Principales

* **Enrutamiento y Orquestación (`app/`):** Punto de entrada de Next.js con inyección global de proveedores de estado, estilos y selección dinámica de vistas.
* **Módulos de Negocio (`features/`):** Encapsulan toda la lógica de dominio, hooks personalizados, llamadas a servicios, tipos y componentes específicos de cada flujo.
* **Integración Geoespacial (`features/mapa/` y `features/consulta/`):** Análisis territorial mediante mapas interactivos, radios de búsqueda y consultas a **OpenStreetMap (Overpass API)** con caché en sesión.
* **Asistencia Conversacional y Recorrido Normativo (`features/chat/` y `features/queryStarted/`):** Interacción guiada para consultas sobre el proceso de habilitación (SSIT / miBA / AGC / Código Urbanístico) y visualización paso a paso de la Vía Express y fuentes oficiales.

## 2. Estructura de Directorios (Producción)

```text
src/
├── app/                        # Configuración raíz de Next.js App Router
│   ├── component/              # Layouts y selectores de vista principal
│   │   ├── PageLayout.tsx
│   │   └── QuerySelector.tsx
│   ├── globals.css             # Estilos globales
│   ├── layout.tsx              # Layout raíz (fuentes, metadatos, Providers)
│   ├── page.tsx                # Página de inicio (/)
│   └── providers.tsx           # Envoltorio de Context Providers globales
│
└── features/                   # Módulos funcionales agrupados por dominio
    ├── chat/                   # Asistente virtual conversacional (Tadia)
    │   ├── AsistenteTadia.tsx
    │   ├── chat-mock.ts
    │   └── components/
    │       └── ChatSimulado.tsx
    ├── consulta/               # Contexto global, formulario inicial y mapa de selección
    │   ├── consulta-context.tsx
    │   ├── consulta-provider.tsx
    │   ├── types.ts
    │   ├── use-consulta.ts
    │   ├── components/
    │   │   ├── Aviso.tsx
    │   │   ├── Consulta.tsx
    │   │   ├── Formulario.tsx
    │   │   ├── Mapa.tsx
    │   │   └── PopUpConfirm.tsx
    │   └── services/
    │       └── Consultar.ts
    ├── main/                   # Landing, animaciones, acciones y resultados iniciales
    │   ├── actions.ts
    │   ├── backend.ts
    │   ├── Main.tsx
    │   ├── types.ts
    │   ├── components/
    │   │   ├── AnimatedBackground.tsx
    │   │   ├── AnimatedVisibility.tsx
    │   │   ├── AuroraBackground.tsx
    │   │   ├── ForumularioV2.tsx
    │   │   ├── LoadingQuery.tsx
    │   │   ├── PopUpConfirm.tsx
    │   │   ├── PopUpUbicacionMapa.tsx
    │   │   ├── QueryErrorCard.tsx
    │   │   ├── ResponseQuery.tsx
    │   │   └── StepCard.tsx
    │   └── Pages/
    │       ├── Banner.tsx
    │       └── HowToWork.tsx
    ├── mapa/                   # Motor geoespacial, capas GIS y consultas Overpass
    │   ├── actionsMap.ts
    │   ├── types.ts
    │   ├── components/
    │   │   ├── Map.tsx
    │   │   ├── MapLoader.tsx
    │   │   ├── MapLoaderCover.tsx
    │   │   ├── MapRadiusControl.tsx
    │   │   ├── MapSearchButton.tsx
    │   │   └── MapStatusBadge.tsx
    │   ├── fixtures/
    │   │   └── consulta.json
    │   ├── hooks/
    │   │   ├── UseAnalysisLayers.ts
    │   │   ├── UseGastronomicLayers.ts
    │   │   └── UseGastronomicPlaces.ts
    │   ├── lib/
    │   │   └── overpass.ts
    │   └── Utils/
    │       ├── map.ts
    │       └── session-cache.ts
    └── queryStarted/           # Vista detallada de resultados, fuentes y Vía Express
        ├── QueryStartedLayout.tsx
        ├── components/
        │   ├── Banner.tsx
        │   ├── FuenteOficialCard.tsx
        │   ├── FuentesOficiales.tsx
        │   ├── QueryAddress.tsx
        │   ├── RecorridoViaExpress.tsx
        │   └── ResultadoHabilitacion.tsx
        └── page/
            └── QueryStarterd.tsx
```

> **Nota sobre `src/components/`:** Los directorios y archivos bajo `components/` corresponden a pruebas/prototipos y no forman parte de la documentación productiva de la aplicación.

## 3. Detalle por Módulos y Responsabilidades

### 3.1. Núcleo de la Aplicación (`app/`)

* **`layout.tsx` & `providers.tsx`:** Configuran la estructura HTML base, cargan los estilos globales (`globals.css`) y envuelven la aplicación en los proveedores de contexto globales (`ConsultaProvider`).
* **`page.tsx` & `app/component/QuerySelector.tsx`:** Actúan como orquestadores de vista. `QuerySelector` evalúa el estado de la consulta activa para alternar entre el flujo inicial (`Main`) y la vista del trámite/consulta ya iniciada (`QueryStarterd`).
* **`app/component/PageLayout.tsx`:** Define el contenedor estructural estándar (navegación, márgenes y distribución general).

### 3.2. Módulo de Consulta y Estado Global (`features/consulta/`)

Centraliza el estado de la consulta y el flujo base de selección de parámetros y ubicación.

* **Estado y Hook (`consulta-context.tsx`, `consulta-provider.tsx`, `use-consulta.ts`, `types.ts`):**
  * `consulta-context.tsx`: Define el contexto de React para los datos de la consulta y sus acciones.
  * `consulta-provider.tsx`: Mantiene el estado centralizado (dirección, coordenadas, actividad/rubro, estados de carga/error, resultado del análisis y flujo de selección).
  * `use-consulta.ts`: Hook de consumo seguro del contexto (`ConsultaContext`) para los componentes que leen o mutan el estado.
  * `types.ts`: Tipos y contratos del dominio de consulta.
* **Componentes (`components/`):**
  * `Formulario.tsx` & `Mapa.tsx`: Captura de datos de la consulta y selección/validación de ubicación en mapa.
  * `PopUpConfirm.tsx` & `Aviso.tsx`: Modales de confirmación de selección y avisos/alertas contextuales.
  * `Consulta.tsx`: Contenedor que coordina el flujo de consulta.
* **Servicios (`services/Consultar.ts`):** Encapsula la llamada de consulta de viabilidad/habilitación.

### 3.3. Módulo Principal y Resultados Iniciales (`features/main/`)

Gestiona la landing, el formulario principal (`ForumularioV2`), las transiciones visuales, las acciones/backend y los estados de respuesta inicial.

* **Vistas de Landing y Guías (`Main.tsx`, `Pages/Banner.tsx`, `Pages/HowToWork.tsx`, `components/StepCard.tsx`):** Presentan la propuesta de valor ("Todo empieza con lo que querés hacer"), el funcionamiento en pasos y las tarjetas explicativas.
* **Captura y Confirmación (`components/ForumularioV2.tsx`, `components/PopUpUbicacionMapa.tsx`, `components/PopUpConfirm.tsx`):** Formulario principal de captura de actividad y ubicación, junto con modales para confirmar coordenadas desde el mapa o validar datos antes de enviar.
* **Estados de Ejecución (`components/LoadingQuery.tsx`, `components/ResponseQuery.tsx`, `components/QueryErrorCard.tsx`):**
  * `LoadingQuery.tsx`: Feedback visual mientras se procesa la consulta.
  * `ResponseQuery.tsx`: Presentación resumida del resultado obtenido.
  * `QueryErrorCard.tsx`: Manejo visual y diagnóstico de errores al consultar.
* **Efectos y Transiciones (`components/AuroraBackground.tsx`, `components/AnimatedBackground.tsx`, `components/AnimatedVisibility.tsx`):** Fondos animados y control de visibilidad/transiciones en la interfaz.
* **Integración y Tipos (`actions.ts`, `backend.ts`, `types.ts`):** Server actions / funciones de coordinación y conectores con el backend para evaluar compatibilidad/rubro/ubicación.

### 3.4. Motor Geoespacial y Capas (`features/mapa/`)

Provee el mapa interactivo, controles de radio, capas de análisis urbano/gastronómico, consultas a Overpass y caché de sesión.

* **Componentes del Mapa (`components/`):**
  * `Map.tsx`: Renderizado principal del mapa y sus interacciones.
  * `MapRadiusControl.tsx`: Control para modificar el radio de búsqueda/análisis (ej. en metros/km).
  * `MapSearchButton.tsx` & `MapStatusBadge.tsx`: Acción de búsqueda en el área visible/radio y badge indicativo del estado del mapa/búsqueda.
  * `MapLoader.tsx` & `MapLoaderCover.tsx`: Indicadores y cubierta de carga mientras se resuelven datos o capas del mapa.
* **Hooks de Capas y Lugares (`hooks/`):**
  * `UseAnalysisLayers.ts`: Gestiona la lógica y renderizado de capas de análisis territorial (parcela, Código Urbanístico, mixtura/usos del suelo, etc.).
  * `UseGastronomicPlaces.ts` & `UseGastronomicLayers.ts`: Consultan, filtran y representan locales gastronómicos / POIs cercanos y su capa visual en el mapa.
* **Servicios, Caché, Utilidades y Fixtures:**
  * `lib/overpass.ts`: Cliente para realizar consultas Overpass QL contra **OpenStreetMap** y obtener puntos de interés / entidades geográficas.
  * `Utils/session-cache.ts`: Caché basada en `sessionStorage` para reutilizar respuestas geoespaciales durante la sesión y reducir llamadas repetidas.
  * `Utils/map.ts`: Utilidades geoespaciales (cálculos de coordenadas, distancias, bounding boxes, formatos).
  * `actionsMap.ts` & `types.ts`: Acciones y tipos específicos del módulo de mapa.
  * `fixtures/consulta.json`: Datos de ejemplo/estructura para pruebas o desarrollo del mapa.

### 3.5. Resultados Detallados y Vía Express (`features/queryStarted/`)

Muestra el diagnóstico completo una vez iniciada/resuelta la consulta, incluyendo compatibilidad, recorrido de Vía Express y respaldo normativo.

* **Estructura de Vista (`page/QueryStarterd.tsx`, `QueryStartedLayout.tsx`, `components/Banner.tsx`, `components/QueryAddress.tsx`):** Layout y encabezados con la actividad consultada, dirección/parcela normalizada y acciones de navegación (como volver a la consulta).
* **Diagnóstico y Recorrido (`components/ResultadoHabilitacion.tsx`, `components/RecorridoViaExpress.tsx`):**
  * `ResultadoHabilitacion.tsx`: Detalla el resultado de compatibilidad/habilitación para el rubro y ubicación elegidos.
  * `RecorridoViaExpress.tsx`: Guía paso a paso del trámite (por ejemplo, inicio en SSIT con miBA, identificación de titular/CUIT, declaración de ubicación/partida/matriz, Certificado de Aptitud Ambiental —CAA—, y evaluación/resolución).
* **Normativa y Fuentes (`components/FuentesOficiales.tsx`, `components/FuenteOficialCard.tsx`):** Presenta las fuentes oficiales y respaldo normativo (ej. resoluciones, leyes, Código Urbanístico, Código de Edificación y enlaces oficiales).

### 3.6. Asistente Conversacional (`features/chat/`)

* **`AsistenteTadia.tsx`:** Componente principal del asistente virtual para responder preguntas contextuales sobre requisitos, pasos o normativa.
* **`components/ChatSimulado.tsx` & `chat-mock.ts`:** Interfaz de chat interactiva y datos/respuestas simuladas o predefinidas para guiar conversaciones y consultas frecuentes.

## 4. Flujo de Datos y Estados

1. **Entrada y Selección de Ubicación:** El usuario completa su consulta (actividad/rubro y dirección) en `ForumularioV2` (o `Formulario`) y confirma la ubicación mediante `PopUpUbicacionMapa` / `PopUpConfirm` o el mapa.
2. **Actualización de Estado Global:** `ConsultaProvider` almacena los datos de la consulta y dispara la ejecución (`actions.ts` / `backend.ts` / `Consultar.ts`), mostrando `LoadingQuery` o `QueryErrorCard` según corresponda.
3. **Cambio de Escenario (`QuerySelector`):** Al contar con una consulta activa/iniciada, `QuerySelector` renderiza `QueryStarterd` bajo `QueryStartedLayout`.
4. **Análisis Geoespacial (`features/mapa`):** Se cargan los datos del entorno y capas (`UseAnalysisLayers`, `UseGastronomicPlaces`, `UseGastronomicLayers`), consultando `overpass.ts` con apoyo de `session-cache.ts` y controles como `MapRadiusControl` y `MapSearchButton`.
5. **Exploración del Caso y Consulta al Asistente:** El usuario revisa `ResultadoHabilitacion`, `RecorridoViaExpress` y `FuentesOficiales`, y puede abrir dudas puntuales en `AsistenteTadia` / `ChatSimulado`.

## 5. Puntos Clave de Mantenimiento

* **Aislamiento por Feature:** Cada módulo (`chat`, `consulta`, `main`, `mapa`, `queryStarted`) agrupa sus propios `types.ts`, `components/`, `hooks/` o `services/`, facilitando cambios localizados sin acoplar vistas no relacionadas.
* **Rendimiento Geoespacial:** Las consultas a Overpass (`lib/overpass.ts`) y la renderización de capas (`UseAnalysisLayers`, `UseGastronomicLayers`) deben mantenerse desacopladas de los componentes de presentación y apoyarse en `session-cache.ts` para evitar re-consultas innecesarias al mover el mapa o cambiar radios.
* **Consistencia entre `features/consulta` y `features/main`:** Verificar que los flujos de captura y confirmación de ubicación (`Formulario` vs. `ForumularioV2`, y los respectivos `PopUpConfirm`) mantengan sincronizado el estado expuesto por `ConsultaProvider`.

---

## Actualización 25/11/2026 — caso único y tramitación asistida (backend 0.6.0)

Detalle completo para el equipo: [`BACKEND/docs/COMUNICADO_FRONTEND_0.6.0.md`](../../../BACKEND/docs/COMUNICADO_FRONTEND_0.6.0.md).

- **Estado:** `features/consulta/consulta-provider.tsx` es la única fuente de verdad. Hero, chat flotante y panel usan la misma conversación (`POST /api/v1/chat`, mismo `conversation_id`). `case` llega solo cuando cambia: se conserva el último. Solo se guarda el `conversation_id` en `sessionStorage`; al recargar se restaura con `GET /api/v1/chat/{id}`.
- **Contrato:** tipos en `features/caso/contract.ts` (chat-1.1, `/territory` 1.3) y helpers fieles (`resumenVia`, `variantFromChat`). Las server actions devuelven `{ ok, data | error }`: Next oculta los `throw` en producción.
- **Diseño UXUI → backend:** Hero A/B/C/D/E y los 7 estados de respuesta se eligen por `missing`, `reply.kind`, `address_not_found` y el código HTTP, no por palabras clave (`variantFromChat`, `variantFromError`). Hero D ("Ver mapa") en `FaltaUbicacion.tsx`.
- **Panel:** `ResultadoHabilitacion` (vía exprés desde `variantes[].eligibility`, costo con fuente, datos del local con su origen y resaltado de `changes`), `RequisitosCaso` (necesitás sí o sí / depende de tu caso / verificá vos, con botones para declarar en el chat), `RecorridoTramite` (18 pasos del flujo del backend con fuente), `FuentesOficiales` (desde `case.sources`), `QueryAddress` (campos reales del contrato). Sin valores inventados ni polígonos falsos en el mapa.
- **Simulación:** ruta `/tramite` (`features/tramite/`): expediente con token por pestaña, kit de muestra en `public/kit/` (generado por `BACKEND/scripts/build_sample_kit.py`), carga y "Esto leyó la IA" para confirmar o corregir, semáforo con fuente, declaraciones, pre-revisión, presentación simulada con certificados y QR marcados "SIMULACIÓN — sin validez oficial", y carpeta para imprimir (`@media print`).
- **Eliminado:** prototipos sin uso (`components/mainStarted`, `resumeCase`, `beforeStart`, `recorridoTramite`), `ChatSimulado`/`chat-mock`, `RecorridoViaExpress` (pasos fijos con errores frente al corpus) y `HowToWork`/`StepCard`.
- **Carga de documentos:** el archivo viaja a la server action en base64 (argumento simple) y la action arma el multipart hacia el backend (`serverActions.bodySizeLimit: 6mb`). Así no dependemos de cómo Next serializa `FormData`.
- **USIG:** la geocodificación inversa reintenta por HTTP si HTTPS falla (USIG cortó HTTPS el 26/11/2026).
- **Next.js 16.4.6** (parche de seguridad sobre 16.4.3).
