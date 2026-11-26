# Comunicado al equipo de Frontend — versión 0.6.0 (MVP)

**Fecha:** 26/11/2026 · **De:** Backend · **Para:** Frontend (y QA)
**Rama:** `backend` (incluye el merge de `origin/frontend` del 24/11). Contratos: [CHAT.md](api/CHAT.md) §7, [API.md](api/API.md) §3, [EXPEDIENTE.md](api/EXPEDIENTE.md).

> **Lo más importante, en 5 líneas**
> 1. En esta versión se modificó **código del frontend** (no solo backend). Lo de abajo detalla cada archivo para que nada los sorprenda. Perdón por no haberlo coordinado antes.
> 2. Hay **una sola fuente de verdad**: `features/consulta/consulta-provider.tsx`. Hero, chat flotante y panel usan la **misma conversación** (`POST /api/v1/chat`).
> 3. Nueva ruta **`/tramite`**: simulación del trámite exprés con documentos del **kit de muestra** (`public/kit/`).
> 4. Para desplegar: hacerlo **desde la rama `backend`** (o mergearla a `frontend`/`main`), **después** de que Render esté en 0.6.0. No hay variables nuevas obligatorias.
> 5. Arreglo crítico de hoy: **USIG cortó HTTPS** y producción daba 502. Backend y frontend ahora pasan solos a HTTP.

---

## 1. Qué cambió para el usuario

| Pantalla | Antes | Ahora |
|---|---|---|
| Hero | Tarjetas de error elegidas por palabras clave; lista fija de rubros (Cafetería, Kiosco…); botón deshabilitado con el campo vacío | Estados del diseño UXUI según el **estado real del backend** (§4). Botones "con mesas / para llevar" que manda el backend. "Ver mapa" cuando falta la dirección. Campo vacío muestra su tarjeta |
| Panel de resultados | "Vía Exprés: Elegibilidad pendiente" siempre; zonificación/catalogado "Desconocido" | Elegibilidad real (cumple / falta confirmar / no cumple), **costo con fuente**, datos del local con su origen y **resaltado de lo que cambió** en el chat |
| Recorrido | 6 pasos fijos (decía "SSIT", "profesional", CAA aparte) | **18 pasos** de la guía del corpus, con fuente, servidos por el backend. Botón "Simular el trámite" |
| Requisitos | No existía | Nuevo apartado **"Requisitos y documentación de tu caso"**: necesitás sí o sí / depende de tu caso / verificá vos, con qué dato desbloquea cada ítem y botones para declararlo |
| Chat flotante | `/assistant` con otra conversación, sin citas | Misma conversación que el hero (`/chat`): lo que se dice ahí **cambia el panel**. Citas `[n]`/`[caso]` desplegables, avisos, aviso de datos personales |
| Fuentes oficiales | Una llamada a la IA por carga, parseo con regex | Lista de `case.sources` (versión y fecha) + enlace al trámite real TAD 2228 |
| Mapa | Rectángulo inventado como "Parcela"; valores por defecto inventados | Solo el polígono oficial (si no viene, solo el marcador); sin valores inventados |
| **`/tramite`** | — | Simulación del trámite (§5) |

## 2. Archivos del frontend

### Nuevos
| Archivo | Para qué |
|---|---|
| `src/features/caso/contract.ts` | Tipos del contrato (`ChatResponse` chat-1.1, `CaseData` /territory 1.3, `CaseRequirements`, `ActionResult`) y helpers fieles: `resumenVia`, `selectedVariant`, `variantFromChat`, `variantFromError`, etiquetas de campos |
| `src/features/caso/oficial.ts` | URL del trámite real TAD 2228 (del corpus) |
| `src/features/chat/CitasRespuesta.tsx` | Texto de la IA con `[n]`/`[caso]` enlazados y fragmento desplegable |
| `src/features/main/components/FaltaUbicacion.tsx` | Hero D: "¿Dónde querés realizar la actividad?" + modal con mapa |
| `src/features/queryStarted/components/RequisitosCaso.tsx` | Apartado de requisitos del caso |
| `src/features/queryStarted/components/RecorridoTramite.tsx` | Recorrido de 18 pasos (reemplaza a `RecorridoViaExpress`) |
| `src/app/tramite/page.tsx` + `src/features/tramite/*` | Simulación: `TramiteSimulado.tsx`, `use-expediente.ts`, `actions.ts`, `types.ts`, `components/{PasoPanel,DocumentoCarga,Semaforo,Certificados}.tsx` |
| `public/kit/*.pdf` | 8 documentos ficticios del kit (los genera `BACKEND/scripts/build_sample_kit.py`; **no editarlos a mano**, ver §5.3) |

### Reescritos (mismo nombre, otra lógica)
| Archivo | Cambio |
|---|---|
| `features/consulta/consulta-provider.tsx` / `consulta-context.tsx` | Estado único y tipado (ver §3). |
| `features/main/actions.ts` | `enviarChat`, `obtenerConversacion`, `consultarTerritorio` devuelven `{ ok, data } \| { ok: false, error }` (§3.2). Se fue `preguntarAlAsistente`. Arreglado el build roto (`actividad`/`direccion` sin definir). Respaldo HTTP para USIG |
| `features/main/components/ForumularioV2.tsx` | Hero con los 5 estados del diseño |
| `features/chat/AsistenteTadia.tsx` | Usa `enviarMensaje` del provider (misma conversación). Acepta `etapa` (lo usa `/tramite`) |
| `features/queryStarted/components/ResultadoHabilitacion.tsx`, `FuentesOficiales.tsx`, `QueryAddress.tsx` | Leen los campos reales del contrato |
| `features/mapa/hooks/UseAnalysisLayers.ts` | Sin valores inventados ni polígonos falsos |
| `features/consulta/components/Mapa.tsx` | Compatibilidad según `compatibility.status`; sin `updateMap` (movía el punto al azar) |
| `features/main/Main.tsx` | Solo `Banner` |
| `app/component/QuerySelector.tsx` | Solo cambió el import del tipo `ConsultaGuardadaItem` (ahora en `consulta-context.tsx`) |
| `app/globals.css` | Reglas `@media print` para la carpeta y los certificados |

### Eliminados (no se importaban o tenían contenido incorrecto frente al corpus)
`components/mainStarted/`, `components/resumeCase/`, `components/beforeStart/`, `components/recorridoTramite/`, `features/consulta/components/{Consulta,Formulario,PopUpConfirm}.tsx`, `features/consulta/services/`, `features/chat/components/ChatSimulado.tsx`, `features/chat/chat-mock.ts`, `features/main/Pages/HowToWork.tsx`, `features/main/components/{StepCard,PopUpConfirm}.tsx`, `features/mapa/fixtures/`, `features/queryStarted/components/RecorridoViaExpress.tsx`.

### Dependencias y configuración
- **Next 16.4.3 → 16.4.6** (parche de seguridad; `next build` ya no frena con el aviso).
- **Agregada:** `qrcode` (+ `@types/qrcode`) para la oblea simulada.
- **Quitadas:** `openai`, `@google/generative-ai` (no se usaban: Groq ya no existe).
- `next.config.mjs`: `experimental.serverActions.bodySizeLimit: "6mb"` (carga de documentos).
- Raíz del repo: `.gitattributes` marca `*.pdf` como **binario** (el sha256 de cada PDF del kit es la lista blanca; si Git les cambia los saltos de línea, el backend los rechaza). `.gitignore` base en la raíz.

## 3. Estado y server actions

### 3.1 Provider (`useConsulta()`)
Campos que cambiaron o son nuevos (los que no se listan siguen igual):

| Campo | Qué es |
|---|---|
| `caso: CaseData \| null` | Último caso del backend. `case` llega solo cuando cambia: **se conserva el último** |
| `chat: ChatResponse \| null` | Última respuesta de `/chat` (`missing`, `quick_replies`, `reply.kind`…) |
| `caseFields`, `cambios` | Datos del caso con su origen (`chat`, `form`, `document`, `system`) y lo que cambió en el último turno |
| `mensajes` | La conversación (hero y chat flotante la comparten) |
| `enviarMensaje(texto, opcion?)` | **La** forma de hablar con el backend. `seleccionarOpcionActividad` envía `choice.option_id` |
| `refrescarCaso()` | Relee el caso (lo usa `/tramite` después de cambiar datos en el formulario) |
| `vistaHero`, `variante`, `errorBackend`, `reintentarEn` | Estado del diseño (§4) y cuenta regresiva de `Retry-After` |
| `consultaConfirmada` | Ahora es el **mismo** `caso` (CaseData), no un objeto armado a mano |
| `pendiente` | `{ activity, address }` para la tarjeta "Esto entendimos" |

**Se fueron:** `resultado`, `updateMap`, `confirmarActividadEnMapa`, `setPendiente`, `OPCIONES_ACTIVIDAD_DEFAULT`. **Storage:** solo `sessionStorage` (`tadia_conversation_id_v2`, `tadia_consultas_v2`, `tadia_case_token_<id>`). Las consultas guardadas con las claves viejas `innova_*` no se migran. Al recargar se restaura con `GET /api/v1/chat/{id}`.

### 3.2 Server actions
Devuelven el error **como dato** (Next oculta el mensaje de los `throw` en producción):

```ts
type ActionResult<T> = { ok: true; data: T } | { ok: false; error: { code; message; status; requestId?; retryAfterSeconds? } }
```

`tsconfig` tiene `strict: false`, así que el tipo expone `data?`/`error?` en ambas ramas: usar `if (!res.ok) … res.error`.

| Action | Backend |
|---|---|
| `main/actions.ts`: `enviarChat`, `obtenerConversacion`, `consultarTerritorio`, `reverseGeocodeCoordenadas` | `/chat`, `/chat/{id}`, `/territory`, USIG |
| `tramite/actions.ts`: `obtenerFlujo`, `crearExpediente`, `obtenerExpediente`, `actualizarExpediente`, `subirDocumento`, `quitarDocumento`, `presentarExpediente`, `cerrarExpediente` | `/flows/…`, `/chat/{id}/case-file`, `/case-files/{id}…` |

`subirDocumento` recibe el archivo **en base64** y arma el multipart en el servidor: pasar `FormData` a una server action llegaba vacío al backend (422).

## 4. Estados del diseño (UXUI) → qué los dispara

| Diseño | Disparador |
|---|---|
| Hero A | sin conversación |
| Hero B "Consultando…" | request de `/chat` en curso |
| Hero C "Esto entendimos" | `state = case_ready` con ubicación → botón "Confirmar y ver recorrido" |
| Hero D falta ubicación | `missing` incluye `address` |
| Hero E / Campo vacío | enviar vacío (validación local, no llama al backend) |
| Rubro ambiguo ("cafetería") | `missing ∋ activity_choice` → texto de la IA + botones (sin tarjeta de error: la persona sí dijo la actividad) |
| Actividad poco específica | `missing ∋ activity` |
| No encontrada | `activity.status = not_found` |
| Información incompleta | `missing ∋ surface_m2` |
| Territorial no disponible | `address_not_found = true` |
| Fuera de alcance | `reply.kind = out_of_scope` |
| Error temporal | HTTP 5xx, sin red, `reply.kind = unavailable`; 429 respeta `Retry-After` |

Implementado en `variantFromChat` / `variantFromError` (`caso/contract.ts`). Reglas de fidelidad aplicadas: faltar un dato o `insufficient_data` **nunca** se muestra como "no permitido"; `compatible` nunca como aprobación; lo condicional siempre como "si corresponde".

## 5. Simulación del trámite (`/tramite`)

### 5.1 Qué hace
Ensayo del trámite exprés (TAD N° 2228, rubro 1.5.3) sobre **el mismo caso** de la consulta:
1. Aviso obligatorio + casilla "entiendo que es una simulación y no subo documentos reales" → `crearExpediente` (devuelve un **token una sola vez**; se guarda en `sessionStorage`).
2. Pasos A1–C6 con su estado (Listo / A revisar / Bloquea / Pendiente / Confirmá lo leído). Cada paso muestra su fuente.
3. Carga de documentos del kit → **"Esto leyó la IA"**: la persona confirma o corrige cada campo. Las **reglas del backend** deciden (semáforo con motivo, acción y fuente).
4. Pre-revisión (B5) → Presentar (B6): certificados, oblea con QR y "Carpeta lista para TAD" marcados **"SIMULACIÓN — sin validez oficial"**, imprimibles (`@media print`). El QR solo contiene ese texto.
5. Checklist de la etapa C. "Cerrar expediente" borra todo.

Superficie y datos del local del formulario son **los mismos del chat**: el panel principal se actualiza.

### 5.2 Kit de muestra (`public/kit/`)
Persona ficticia: María Ejemplo Muestra, DNI 11.111.111, CUIT 27-11111111-7, local Av. Corrientes 2500, 40 m². Errores a propósito: `constancia_cuit_distinto`, `contrato_otra_direccion` (otra parcela), `contrato_vencido`, `contrato_entrepiso_240m2`. **Guion sugerido para la demo:** cargar `contrato_otra_direccion.pdf` → bloquea por SMP → "Quitar y cargar otro" → `contrato_ok.pdf`.

### 5.3 Reglas que no hay que romper
- El backend **solo acepta los PDF del kit** (por sha256). Cualquier otro archivo → "Usá el kit de muestra". **No** editar, re-exportar ni comprimir esos PDF; si hace falta cambiarlos: `python scripts/build_sample_kit.py` en `BACKEND/` (regenera ambas copias y el manifiesto).
- Las lecturas del kit ya están **precargadas en producción** (no gastan cuota de IA y responden al instante).

## 6. Backend: lo que el frontend tiene que saber

- **Contratos aditivos** (nada se rompió): `/territory` 1.3 (`premises`, `case_requirements`, `variantes[].cost`, check `surface_max_effective_m2`); `/chat` chat-1.1 (`case_fields`, `changes`, `pending_checks`, `address_not_found`); endpoints de expediente y `GET /api/v1/flows/ddrr_expres_1_5_3`.
- El chat reconoce sin IA frases como "no tiene entrepiso", "está en una galería", "es un local a la calle", "es PH", "es accesible", y reevalúa la vía.
- **USIG:** si HTTPS falla, backend y frontend usan HTTP 10 minutos (log `USIG HTTPS no disponible`). Así seguimos funcionando con el corte de hoy.
- Producción: migraciones `20261125100000` y `20261125110000` **ya aplicadas** (con respaldo previo). La base quedó en 245 MB de 500.

## 7. Despliegue

1. Backend: push de la rama `backend` → Render despliega 0.6.0 (`/api/v1/health` debe decir `"version":"0.6.0"`).
2. Frontend: desplegar **desde la rama `backend`** (o mergearla en la de ustedes; ya contiene su trabajo del 24/11). Secretos en Cloudflare, sin cambios: `BACKEND_URL`, `SGI_BACKEND_PROXY_SECRET`, `OVERPASS_TOKEN`. `npm ci && npm run build` debe pasar sin errores.
3. Verificación rápida: §8.

## 8. Cómo probar (QA)

- Backend: `python -m scripts.smoke_demo --base-url https://<servicio>.onrender.com` recorre toda la demo por HTTP.
- Navegador:
  1. "Quiero abrir una cafetería en Av. Corrientes 2500" → botones con mesas / para llevar.
  2. "Solo para llevar, 40 m2" → "Esto entendimos" → panel: Vía Exprés "Falta confirmar datos", costo "Gratuito".
  3. En Requisitos tocar "No tiene entrepiso" → el dato aparece resaltado con origen "Lo dijiste en el chat".
  4. En el chat: "el local tiene 250 m2" → Vía Exprés "No cumple una condición" y aviso; volver a 40.
  5. "Simular el trámite" → completar con la persona de muestra → kit → presentar → imprimir.
  6. Campo vacío, dirección inexistente ("Calle Falsa 123") y una pregunta ajena ("capital de Francia") muestran sus tarjetas.

## 9. Pendientes conocidos (no bloquean la demo)

- La barra flotante "Consultas" (`QuerySelector`) tapa parte del recorrido en pantallas de ~1366 px (se puede contraer). No la tocamos: es de ustedes.
- `eslint` marca reglas `react-hooks/*` en archivos que ya existían (`QuerySelector`, `TextoCambioTypeWriter`, `AnimatedVisibility`, `AuroraBackground`, `features/mapa/*`). El código nuevo no agrega errores.
- `tsc --noEmit` sin `next-env.d.ts` reporta los imports de CSS y la prop `jsx` de `AuroraBackground`; `next build` compila bien.
- En local, sin `OVERPASS_TOKEN`, la capa de comercios cercanos da 500 en consola (el mapa funciona igual).
- Seguir pendiente de la entrega anterior: rotar `GROQ_TOKEN`/`OVERPASS_TOKEN` (siguen en el historial de Git).
