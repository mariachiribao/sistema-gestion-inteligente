# Comunicado al equipo de Frontend — backend v0.4.0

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
| 4 | Alta | Leer los errores como `error.message` (hoy se lee `detail` / `message`, que no existen) y enviar la IP real del usuario con el secreto compartido | §5 |
| 5 | Media | Quitar los valores por defecto inventados del contexto del caso | §4 |
| 6 | Media | Revisar los textos de pasos y requisitos: hay diferencias con el corpus oficial (TAD, profesional, CAA) | §4 |
| 7 | Baja | Opcional: dejar que `/territory` interprete el texto libre y retirar Groq por completo | §6 |

---

## 2. Urgente: credenciales publicadas en el repositorio

`FRONTEND/app/.open-next/cloudflare/next-env.mjs` (commit `17caa75`, 02/11/2026) contiene **los valores reales** de `GROQ_TOKEN` y `OVERPASS_TOKEN` (producción y desarrollo). Hay 1.473 archivos de `.open-next/` versionados, aunque `.gitignore` ya los excluye: se agregaron antes de esa regla.

1. **Rotar las dos claves ya** (Groq: <https://console.groq.com/keys>). Borrar el archivo no alcanza: queda en el historial de Git.
2. Dejar de versionar los artefactos de build (el `.gitignore` ya los cubre):
   ```bash
   git rm -r --cached FRONTEND/app/.open-next FRONTEND/app/.wrangler
   ```
3. Cargar los secretos solo en Cloudflare (`wrangler secret put …`) o en `.dev.vars` (ignorado por Git).

Cuando se migre a `/assistant` (§3) y al intérprete del backend (§6), `GROQ_TOKEN` deja de ser necesario.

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
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query_run_id: queryRunId, question: pregunta.trim() }),
    cache: "no-store",
  });
  const data = await res.json();
  if (!res.ok) throw new BackendError(data.error); // ver §5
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

## 5. Errores del backend

Todas las respuestas de error tienen el mismo formato:

```json
{ "error": { "code": "RATE_LIMITED", "message": "Demasiadas solicitudes…", "request_id": "…", "details": { "retry_after_seconds": 12 } } }
```

`consultarTerritorioConDatos` hoy lee `err.detail || err.message`, que **no existen**. Usar `err.error.message` (ya está en español y es apto para el usuario) y conservar `err.error.request_id` para soporte. Casos a manejar:

- **`429 RATE_LIMITED`:** esperar `Retry-After`; no reintentar en bucle.
- **`404 QUERY_RUN_NOT_FOUND`** (`/assistant`): la consulta no existe. Volver a consultar `/territory`.
- **`422`:** campos en `error.details.fields`.

**Límite por usuario: enviar la IP real.** El backend limita por IP: 30 consultas/min a `/territory` y 10/min a `/assistant`. Las llamadas salen de los *server actions* (Cloudflare), así que sin más datos el backend ve una sola IP y **todos los usuarios compartirían el límite**. Para evitarlo, en cada `fetch` al backend agregar:

```ts
import { headers } from "next/headers";

async function backendHeaders(): Promise<Record<string, string>> {
  const h = await headers();
  const ip = h.get("cf-connecting-ip") ?? h.get("x-forwarded-for")?.split(",")[0]?.trim();
  return {
    "Content-Type": "application/json",
    "X-SGI-Proxy-Token": process.env.SGI_BACKEND_PROXY_SECRET!, // secreto de servidor: nunca NEXT_PUBLIC_
    ...(ip ? { "X-SGI-Client-IP": ip } : {}),
  };
}
```

- `SGI_BACKEND_PROXY_SECRET`: lo entrega Backend por un canal privado. Cargarlo con `wrangler secret put SGI_BACKEND_PROXY_SECRET` (y en `.dev.vars` para local). **No** va en `wrangler.jsonc` ni en el repo.
- Sin el secreto correcto, el backend ignora `X-SGI-Client-IP`, así que nadie puede cambiar su IP para saltear el límite.

---

## 6. Opcional: retirar Groq por completo

`parseWithGroq` y `extraerActividadDesdeTexto` usan Groq para extraer actividad, dirección y m² del texto libre. El backend ya lo hace:
- `POST /api/v1/territory` acepta `{"query": "Quiero abrir una cafetería en Corrientes 2500, 40 m2"}`;
- extrae los datos con reglas y, si se activa `AI_INPUT_INTERPRETER_ENABLED`, con Gemini;
- verifica cada dato contra el texto (sin inventar números) y devuelve candidatos de actividad para confirmar.

Ver [API.md §3](api/API.md#3-post-apiv1territory). Si se adopta, avisar a Backend para activar el intérprete en Render. Después se puede eliminar la dependencia `openai` y `GROQ_TOKEN`.

---

## 7. Qué NO tocar

- **Migraciones y base de datos.** El historial de migraciones se reconcilió con producción el 17/11. **Nadie** aplica migraciones viejas ni SQL a mano en Supabase: las carpetas `supabase/migrations_archive/` son solo registro, y una de ellas borra todas las tablas. Todo cambio de esquema lo hace Backend con migraciones nuevas ([OPERACION.md §4](OPERACION.md)).
- **Supabase desde el frontend.** El frontend no se conecta a Supabase: las tablas no tienen permisos para `anon`/`authenticated`. Todo pasa por la API del backend.
- **`POST /api/v1/queries`.** Retirado (`410 ENDPOINT_RETIRED`); lo reemplaza `/assistant`.
- **URL del backend:** `BACKEND_URL=https://sistema-gestion-inteligente.onrender.com` (sin cambios).

---

## 8. Casos de prueba sugeridos (QA)

Usar como base la consulta `{"activity_code":"1.5.3","activity":"Alimentación en general para llevar","address":"Corrientes 2500","surface_m2":40}`:

| Pregunta | Esperado |
|---|---|
| ¿Qué trámite tengo que hacer y dónde lo inicio? | `ok`, cita `[caso]` y F-05 |
| ¿Y después me inspeccionan? (seguimiento, sin historial) | `ok`, responde sobre la inspección posterior |
| ¿El personal necesita carnet de manipulador? Mi DNI es 30.123.456 | `ok`, cita F-13; warning `PERSONAL_DATA_REDACTED` |
| ¿Cuál es la capital de Francia? | `no_evidence` |
| `query_run_id` inexistente | `404 QUERY_RUN_NOT_FOUND` |
| Pregunta de 1001 caracteres | `422 VALIDATION_ERROR` |

Dudas: canal de Backend. Cualquier error, adjuntar el `request_id`.
