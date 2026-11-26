# Comunicado al equipo de Frontend — backend v0.4.0

> **Hay una versión más nueva:** [COMUNICADO_FRONTEND_0.6.0.md](COMUNICADO_FRONTEND_0.6.0.md) (26/11/2026).

**Fecha:** 18/11/2026 · **De:** Backend · **Para:** Frontend (y QA para los casos de prueba)

El backend ya tiene un asistente con IA que responde **solo** con las fuentes oficiales integradas y **con citas verificables** (`POST /api/v1/assistant`). Está desplegado y probado en producción. Este documento explica qué cambiar en el frontend para usarlo, qué corregir de paso y qué no hay que tocar.

Contrato completo: [API.md](api/API.md) (§3 `/territory`, §4 `/assistant`, §7 errores) · ejemplos reales en [`api/`](api/).

---

## 1. Resumen: qué hacer

| # | Prioridad | Qué | Dónde |
|---|---|---|---|
| 1 | **Urgente** | Rotar `GROQ_TOKEN` y `OVERPASS_TOKEN`: están publicados en el repo, y sacar `.open-next/` y `.wrangler/` del control de versiones | §2 |
| 2 | Alta | Reemplazar el chat con Groq (`preguntarSobrePaso`) por `POST /api/v1/assistant` | §3 |
| 3 | Alta | No reutilizar el resultado de `/territory` entre usuarios distintos (mezclaría las conversaciones) | §3.3 |
| 4 | Alta | Leer los errores como `error.message` (hoy se lee `detail` / `message`, que no existen) | §6 |
| 5 | Media | Opcional pero recomendado: que cada usuario tenga su propio límite de uso (no rompe nada si se posterga) | §5 |
| 6 | Media | Quitar los valores por defecto inventados del contexto del caso | §4 |
| 7 | Media | Revisar los textos de pasos y requisitos: hay diferencias con el corpus oficial (TAD, profesional, CAA) | §4 |
| 8 | Baja | Opcional: dejar que `/territory` interprete el texto libre y retirar Groq por completo | §7 |
| 9 | Alta | Mapa: pedir el polígono real (`include_geometry: true`) y no dibujar un rectángulo cuando no viene | §10 |
| 10 | Alta | "Cafetería" sola ahora es ambigua: mostrar la elección consumo en el local / para llevar | §11 |

---

## 2. Urgente: credenciales publicadas en el repositorio

`FRONTEND/app/.open-next/cloudflare/next-env.mjs` (commit `17caa75`, 02/11/2026) contiene **los valores reales** de `GROQ_TOKEN` y `OVERPASS_TOKEN` (producción y desarrollo). Hay 1.473 archivos de `.open-next/` versionados, aunque `.gitignore` ya los excluye: se agregaron antes de esa regla.

1. **Rotar las dos claves ya** (Groq: <https://console.groq.com/keys>). Borrar el archivo no alcanza: queda en el historial de Git.
2. Dejar de versionar los artefactos de build (el `.gitignore` ya los cubre):
   ```bash
   git rm -r --cached FRONTEND/app/.open-next FRONTEND/app/.wrangler
   ```
3. Cargar los secretos solo en Cloudflare (`wrangler secret put …`) o en `.dev.vars` (ignorado por Git).

Cuando se migre a `/assistant` (§3) y al intérprete del backend (§7), `GROQ_TOKEN` deja de ser necesario.

---

## 3. Chat del paso a paso → `POST /api/v1/assistant`

### 3.1 Por qué

`preguntarSobrePaso` (`src/features/main/actions.ts`) hoy:
- manda a Groq un *prompt* con un resumen escrito a mano, sin fuentes ni citas;
- no puede demostrar de dónde sale cada respuesta (requisito TECBA: "IA solo con información de las fuentes integradas" y trazabilidad);
- tiene un texto que en partes no coincide con el corpus (§4).

`/assistant`:
- busca en 12 fuentes oficiales y la guía del equipo (235 fragmentos);
- responde solo con lo que encuentra y **verifica cada cita**;
- dice "no encuentro esa información" cuando no hay evidencia;
- audita cada pregunta.

### 3.2 Cómo

1. `POST /api/v1/territory` (como hoy) → guardar `trace.query_run_id`.
2. Por cada pregunta del usuario:

```ts
// src/features/main/actions.ts (server action)
export async function preguntarAlAsistente(queryRunId: string, pregunta: string): Promise<AssistantResponse> {
  const res = await fetch(`${process.env.BACKEND_URL}/api/v1/assistant`, {
    method: "POST",
    headers: await backendHeaders(), // §5
    body: JSON.stringify({ query_run_id: queryRunId, question: pregunta.trim() }),
    cache: "no-store",
  });
  const data = await res.json();
  if (!res.ok) throw new BackendError(data.error); // ver §6
  return data as AssistantResponse;
}
```

- **No hace falta enviar historial:** el servidor guarda la conversación de cada `query_run_id` (hasta 5 intercambios), así que "¿y cuánto dura?" funciona solo.
- **Para dar contexto del paso**, se puede anteponer el título del paso a la pregunta, por ejemplo `Sobre el paso "Ingresar a TAD": ¿necesito clave miBA nivel 3?`. Máximo 1000 caracteres en total.
- **Para empezar una conversación nueva** (otra dirección u otra actividad): nueva consulta a `/territory`, que devuelve un nuevo `query_run_id`.
- **Tiempo de respuesta:** 7–9 s en producción (Render gratuito + Gemini). Mostrar un indicador ("Consultando las fuentes…") y no permitir enviar otra pregunta mientras tanto.

### 3.3 Importante: no compartir el `query_run_id` entre usuarios

`consultarTerritorioConDatos` guarda el resultado de `/territory` en `territoryCache`, un `Map` en memoria del *server action*. Ese `Map` es compartido por **todos los usuarios** que atiende la misma instancia del worker. Si dos personas consultan la misma actividad y dirección, recibirían el mismo `query_run_id`, y la conversación de una se mezclaría con la de la otra (el asistente usaría las preguntas de la primera como contexto de la segunda).

**Pedido:** no cachear `/territory` en el servidor (o cachear solo el resultado sin `trace.query_run_id` y hacer siempre una consulta nueva antes de abrir el chat). Si se quiere evitar repetir la consulta, guardar el resultado en el **estado del cliente** (por sesión del navegador).

### 3.4 Qué mostrar según `status`

| `status` | Mostrar |
|---|---|
| `ok` | `answer`, con las citas `[1]`, `[2]`, `[caso]` como enlaces o tooltips a `citations` (§3.5). |
| `no_evidence` | El `answer` tal cual ("No encuentro esa información en las fuentes integradas…"). **No es un error**: estilo neutro. |
| `unsupported` | El `answer` tal cual (pide reformular). |
| `unavailable` | El `answer` tal cual. Si viene `retry_after_seconds`, deshabilitar el reintento durante ese tiempo. |

Si `warnings` incluye `PERSONAL_DATA_REDACTED`, avisar: *"Quitamos datos personales de tu consulta (DNI, teléfonos, correos). No hace falta incluirlos."*

### 3.5 Citas y fuentes

- `citations[]` con `n` numérico: un fragmento del corpus.
  - Con `official: true`: mostrar `title` + `section` y enlazar `url`.
  - Con `official: false`: es la **guía del equipo**. Mostrar `label` ("Síntesis del equipo basada en F-03, F-04…") y enlazar cada `official_sources[].url`.
  - **Recomendado:** permitir desplegar `fragment` (el texto exacto citado), así el usuario verifica que la frase está respaldada.
- `n: "caso"`: el resultado de la consulta territorial (rubro, compatibilidad, trámite).
- `sources[]`: lista sin duplicados para un bloque "Fuentes consultadas".
- Texto fijo sugerido debajo del chat: *"Respuestas orientativas generadas con IA a partir de fuentes oficiales. No reemplazan la normativa ni la evaluación de la AGC."*

### 3.6 Tipos TypeScript

```ts
export type AssistantStatus = "ok" | "no_evidence" | "unsupported" | "unavailable";

export interface AssistantCitation {
  n: number | "caso";
  source_code: string;            // "F-05", "GUÍA-SGI", "CASO"
  title: string;
  section?: string | null;
  fragment?: string | null;
  url?: string | null;
  official: boolean;
  label?: string | null;          // solo guía del equipo
  official_sources?: { source_code: string; title: string; url: string | null }[];
  chunk_id?: number;
  sources?: string[];             // solo n = "caso"
}

export interface AssistantSource {
  origin: "consulta_territorial" | "corpus_normativo";
  codes: string[];
  name: string;
  url: string | null;
  source_version_id: number | null;
  display_code?: string | null;   // solo corpus_normativo ("F-05")
  version?: string | null;        // solo consulta_territorial
}

export interface AssistantResponse {
  status: AssistantStatus;
  answer: string;
  citations: AssistantCitation[];
  sources: AssistantSource[];
  warnings: string[];
  model: string | null;
  query_run_id: string | null;
  parent_query_run_id: string;
  retry_after_seconds?: number;
  trace: { persistence_status: string; latency_ms: number };
  request_id: string;
  generated_at: string;
}

export interface BackendErrorBody {
  error: { code: string; message: string; request_id: string; details?: Record<string, unknown> };
}
```

---

## 4. Contenido: valores inventados y diferencias con el corpus

**Valores por defecto inventados.** `preguntarSobrePaso` completa los datos faltantes con valores fijos: actividad "Cafetería / gastronomía", plancheta/SMP "12", zonificación "Área de Alta Mixtura 4", rubro "1.5", "Ubicación compatible". Si la consulta no trae un dato, el modelo lo da por cierto. Con `/assistant` esto desaparece, porque el contexto sale del `query_run` real. Si se mantiene algún texto local, mostrar "sin dato" en lugar de un valor inventado.

**Diferencias con el corpus oficial** (para la vía exprés, rubro 1.5.3 "para llevar"):

| El texto actual dice | El corpus dice | Fuente |
|---|---|---|
| Plataforma SSIT con miBA | Se inicia en **TAD** (trámite N° 2228, "Habilitación de actividad económica exprés"), dentro de la plataforma SSIT | F-05, F-09 |
| Anexo Técnico firmado por **profesional responsable** | En la Declaración Responsable **Exprés no interviene un Profesional Responsable** (Res. 96/AGC/25 art. 23 inc. a). Solo el certificado de sobrecarga, si corresponde | F-03 |
| El CAA se tramita en Impacto Ambiental (Paso 4) | En la vía exprés **el sistema genera automáticamente** el Certificado de Aptitud Ambiental al completar los formularios | F-05 paso 6 |
| Rubro por defecto 1.5 "Alimentación general y gastronomía" | Para **consumo en el local** es 1.5 (DDRR con plano); para llevar es **1.5.3** (DDRR exprés). Decisión de datos pendiente (D1 en [ESTADO.md](ESTADO.md#5-pendientes-y-deuda-conocida)) | F-01, F-03 Anexo II |

Si los pasos del *stepper* se escribieron con el mismo resumen, conviene revisarlos con la guía del corpus (`DATA/corpus/corpus_unificado_cafeteria_para_llevar.md`, sección 1: tabla de 15 pasos con su fuente).

---

## 5. Límite de uso por usuario (opcional, recomendado)

**Qué pasa hoy.** El backend limita cuántas consultas acepta por minuto desde cada IP: 30 a `/territory` y 10 a `/assistant`. Como el frontend llama al backend desde sus *server actions* (en Cloudflare), el backend no ve la IP de cada persona sino la de Cloudflare, así que **todos los usuarios comparten ese límite**. Entre todos pueden hacer 10 preguntas por minuto al asistente. Para pruebas del equipo alcanza; con más gente, empezarían a ver "Demasiadas solicitudes" (`429`).

**La solución:** que el servidor del frontend le diga al backend quién es el usuario, con un secreto para que nadie más pueda hacerse pasar por él.

**¿Es obligatorio? No.** No implementarlo no rompe nada:

| Situación | Qué pasa |
|---|---|
| Nadie configuró nada (hoy) | Funciona como siempre: límite compartido |
| Backend cargó el secreto, Frontend todavía no envía nada | Igual que hoy. Sin errores |
| Frontend envía un secreto equivocado o vencido | Se ignora y queda el límite compartido. Sin errores |
| Los dos configurados con el mismo secreto | Cada usuario tiene su propio límite ✅ |

**Cómo implementarlo** (unos minutos):
1. Backend les pasa el secreto por un canal privado (nunca por el repo ni por el chat del grupo).
2. Cargarlo como secreto del worker: `wrangler secret put SGI_BACKEND_PROXY_SECRET`. En local, en `.dev.vars`. No va en `wrangler.jsonc` ni en variables `NEXT_PUBLIC_*`.
3. Usar estos encabezados en todos los `fetch` al backend (`/territory`, `/assistant`, etc.):

```ts
import { headers } from "next/headers";

// Encabezados para llamar al backend desde un server action.
export async function backendHeaders(): Promise<Record<string, string>> {
  const result: Record<string, string> = { "Content-Type": "application/json" };
  const secret = process.env.SGI_BACKEND_PROXY_SECRET;
  if (secret) {
    const h = await headers();
    const ip = h.get("cf-connecting-ip") ?? h.get("x-forwarded-for")?.split(",")[0]?.trim();
    if (ip) {
      result["X-SGI-Proxy-Token"] = secret;
      result["X-SGI-Client-IP"] = ip;
    }
  }
  return result;
}
```

Si el secreto no está cargado, la función devuelve solo `Content-Type` y todo sigue funcionando. Si alguna vez se rota, hay que cambiarlo en Render y en Cloudflare a la vez; mientras no coincidan, se vuelve al límite compartido, sin errores.

---

## 6. Errores del backend

Todas las respuestas de error tienen el mismo formato:

```json
{ "error": { "code": "RATE_LIMITED", "message": "Demasiadas solicitudes…", "request_id": "…", "details": { "retry_after_seconds": 12 } } }
```

`consultarTerritorioConDatos` hoy lee `err.detail || err.message`, que **no existen**. Usar `err.error.message` (ya está en español y es apto para el usuario) y conservar `err.error.request_id` para soporte. Casos a manejar:

- **`429 RATE_LIMITED`:** demasiadas consultas en un minuto (ver §5). Mostrar *"Hay mucha demanda, probá de nuevo en unos segundos"*, esperar lo que indica `Retry-After` y no reintentar en bucle.
- **`404 QUERY_RUN_NOT_FOUND`** (`/assistant`): la consulta no existe. Volver a consultar `/territory`.
- **`422`:** campos en `error.details.fields`.

---

## 7. Opcional: retirar Groq por completo

`parseWithGroq` y `extraerActividadDesdeTexto` usan Groq para extraer actividad, dirección y m² del texto libre. El backend ya lo hace:
- `POST /api/v1/territory` acepta `{"query": "Quiero abrir una cafetería en Corrientes 2500, 40 m2"}`;
- extrae los datos con reglas y, si se activa `AI_INPUT_INTERPRETER_ENABLED`, con Gemini;
- verifica cada dato contra el texto (sin inventar números) y devuelve candidatos de actividad para confirmar.

Ver [API.md §3](api/API.md#3-post-apiv1territory). Si se adopta, avisar a Backend para activar el intérprete en Render. Después se puede eliminar la dependencia `openai` y `GROQ_TOKEN`.

---

## 8. Qué NO tocar

- **Migraciones y base de datos.** El historial de migraciones se reconcilió con producción el 17/11. **Nadie** aplica migraciones viejas ni SQL a mano en Supabase: las carpetas `supabase/migrations_archive/` son solo registro, y una de ellas borra todas las tablas. Todo cambio de esquema lo hace Backend con migraciones nuevas ([OPERACION.md §4](OPERACION.md)).
- **Supabase desde el frontend.** El frontend no se conecta a Supabase: las tablas no tienen permisos para `anon`/`authenticated`. Todo pasa por la API del backend.
- **`POST /api/v1/queries`.** Retirado (`410 ENDPOINT_RETIRED`); lo reemplaza `/assistant`.
- **URL del backend:** `BACKEND_URL=https://sistema-gestion-inteligente.onrender.com` (sin cambios).

---

## 9. Casos de prueba sugeridos (QA)

Usar como base la consulta `{"activity_code":"1.5.3","activity":"Alimentación en general para llevar","address":"Corrientes 2500","surface_m2":40}`:

| Pregunta | Esperado |
|---|---|
| ¿Qué trámite tengo que hacer y dónde lo inicio? | `ok`, cita `[caso]` y F-05 |
| ¿Y después me inspeccionan? (seguimiento, sin historial) | `ok`, responde sobre la inspección posterior |
| ¿El personal necesita carnet de manipulador? Mi DNI es 30.123.456 | `ok`, cita F-13; warning `PERSONAL_DATA_REDACTED` |
| ¿Cuál es la capital de Francia? | `no_evidence` |
| `query_run_id` inexistente | `404 QUERY_RUN_NOT_FOUND` |
| Pregunta de 1001 caracteres | `422 VALIDATION_ERROR` |

---

## 10. Polígono de la parcela en el mapa

**Problema.** El polígono que se ve en el mapa no es el de la parcela. `consultarTerritorioConDatos` no envía `include_geometry`, y el backend lo toma como `false`: `territory.parcel.geometry` llega en `null`. Entonces `UseAnalysisLayers.ts` dibuja `createOrientedBoxPolygon(lng, lat, 12, 22, -18)`, un rectángulo genérico de 12 × 22 m girado −18° que se presenta como "Parcela".

**Backend.** Carga los polígonos oficiales (dataset *Parcelas* de BA Data, 318.046 parcelas) en PostGIS con `scripts/load_parcel_geometries.py`. Con `include_geometry: true`, `territory.parcel.geometry` trae el `MultiPolygon` real (EPSG:4326; la parcela piloto tiene 6 vértices y ~200 bytes) y `geometry_status: "cached"`. También responde `GET /api/v1/map/parcel/{smp}` (Feature GeoJSON).

**Frontend:**
1. En `features/main/actions.ts`, agregar `include_geometry: true` al payload de `/territory`.
2. En `UseAnalysisLayers.ts`, si `parcel.geometry` es `null`, **no dibujar polígono**: mostrar solo el marcador y un texto como "Contorno de la parcela no disponible" (`geometry_status` dice por qué). Un rectángulo inventado presentado como "Parcela" contradice el requisito de no mostrar información sin respaldo.
3. Ya se dibujan `Polygon` y `MultiPolygon`; no hace falta otro cambio.

Mientras el backend no tenga los polígonos cargados, el punto 1 no rompe nada: `geometry` sigue en `null`.

---

## 11. Rubro ambiguo: "cafetería"

Una cafetería puede ser **1.5**, "Alimentación en general y gastronomía", con consumo en el local: Declaración Responsable **Con Plano**, con profesional responsable. O puede ser **1.5.3**, "Alimentación en general para llevar": Declaración Responsable **Exprés**, gratuita, en TAD. El backend ya no elige por la persona:

| Texto | `activity` en la respuesta |
|---|---|
| "Quiero abrir una cafetería en …" o "un café en …" | `status: "ambiguous"`, `candidates: [1.5, 1.5.3]`; respuesta `needs_activity_confirmation`, todavía sin trámite |
| "… cafetería para llevar …" o "café take away" | `code: "1.5.3"` → `DDRR_E` (exprés) |
| "… cafetería con mesas …" o "con consumo en el local" | `code: "1.5"` → `DDRR_CP` (con plano) |

**Qué hacer:**
1. Con `activity.status === "ambiguous"`, preguntar "¿Vas a tener mesas para consumir en el local o solo venta para llevar?" con los dos `candidates`.
2. Reenviar `/territory` con el `activity_code` elegido.

**Condiciones de la vía (nuevo en 0.4.1).** Cada variante de `procedures.items[].variantes[]` trae `eligibility.checks[]`. Mostrar los `not_met` como bloqueo (por ejemplo "250 m² supera el máximo de 200 m² de la vía exprés": el estado es `partial`), los `unknown` y `needs_review` como "a verificar", y los `self_check` como lista de control para la persona (entrepiso, accesibilidad, tipo de ubicación). Si la consulta en texto libre dice "de 40 m2", la superficie ya viene en `query.parameters.surface_m2`: no hace falta extraerla en el frontend.

Un rubro reconocido por alias provisional (por ejemplo "cafetería para llevar") también pide confirmación: reenviar con `activity_code`, porque `confirm_activity: true` no alcanza para un alias provisional. La ubicación y la vista previa de compatibilidad ya vienen calculadas en la primera respuesta.

## 12. Nuevo en 0.5.0: chat conversacional → `POST /api/v1/chat`

**Reemplaza lo de §3 y §11 para la experiencia principal.** El chat vive en el backend: la persona escribe como en cualquier chatbot y la IA del backend pregunta lo que falte ("¿vas a tener mesas o es solo para llevar?", la dirección, los m²), evalúa el caso y después responde con fuentes citadas. Qué rubro corresponde, si es compatible y qué trámite aplica lo sigue decidiendo el motor determinista.

- Una llamada por mensaje: `{ "conversation_id": null | "<uuid>", "message": "…" }`. El historial lo guarda el servidor.
- Mostrar `reply.text`, `reply.notices` (solo cuando vienen) y `reply.citations` (mismas reglas que §3.5).
- El panel del caso se dibuja con `case`, que tiene **el mismo formato que `/territory`**; solo viene cuando `case_changed` es `true`.
- Los botones son opcionales: la persona puede responder escribiendo. `quick_replies` queda disponible si más adelante se quieren mostrar (al tocar uno se envía `choice.option_id`).
- El cuadro principal de la página y el chat flotante deben usar la **misma** conversación (`conversation_id`).
- Server actions: llamar con la URL completa (`${BACKEND_URL}/api/v1/chat`); una ruta relativa falla con "Failed to parse URL".
- Con el chat ya no hacen falta Groq, `parseWithGroq`, `extraerActividadDesdeTexto` ni `preguntarSobrePaso`.

Contrato y ejemplos: [CHAT.md](api/CHAT.md) y `api/ejemplo-chat-*.json`.

Dudas: canal de Backend. Cualquier error, adjuntar el `request_id`.
