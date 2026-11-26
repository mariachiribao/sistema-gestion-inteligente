# Chat conversacional — `POST /api/v1/chat` (borrador `chat-1.0`)

**Estado:** implementado en 0.5.0. El contrato puede ajustarse con lo que pida frontend.
Ejemplos: [`ejemplo-chat-1-falta-direccion.json`](ejemplo-chat-1-falta-direccion.json) … [`ejemplo-chat-5-fuera-de-alcance.json`](ejemplo-chat-5-fuera-de-alcance.json). Cada archivo trae el request en `_request` (campo solo del ejemplo, no viene en la respuesta real). El `case` de los ejemplos 2 y 3 es una respuesta real de `/territory` en producción (23/11/2026).

---

## 1. Qué es

Un único endpoint para toda la conversación. La persona escribe como en cualquier chat; la IA del backend conduce: pregunta lo que falte ("¿con mesas o para llevar?", "¿en qué dirección?", "¿cuántos m²?"), evalúa el caso cuando tiene los datos y después responde preguntas con fuentes citadas.

**Lo que decide la IA:** qué preguntar, cómo y en qué orden; cómo explicar el resultado.
**Lo que decide el backend (determinista):** qué datos se aceptan (rubro del catálogo, dirección de USIG, m² escritos por la persona), qué falta, qué opciones son válidas, y todo el resultado: parcela, compatibilidad, vía de trámite, requisitos. La IA nunca elige el rubro ni cambia el resultado.

El frontend **no** arma preguntas, no interpreta texto y no necesita Groq: envía el mensaje y muestra lo que vuelve.

## 2. Request

```json
{ "conversation_id": null, "message": "quiero abrir una cafeteria en av corrientes 2500", "choice": null }
```

| Campo | Tipo | Descripción |
|---|---|---|
| `conversation_id` | UUID \| null | `null` en el primer mensaje. Después, siempre el que devolvió el backend. Inexistente → `404 CONVERSATION_NOT_FOUND`. |
| `message` | string 0–1000 | Lo que escribió la persona. Puede ir vacío solo si viene `choice`. |
| `choice` | `{ "option_id": string }` \| null | Cuando la persona toca un botón de `quick_replies`. Enviar el `option_id` tal cual. Un `option_id` que no está entre las opciones vigentes se ignora y la IA vuelve a preguntar. |

El historial lo guarda el servidor: no se envía. Para empezar de cero, `conversation_id: null`.

## 3. Response

```jsonc
{
  "contract_version": "chat-1.0",
  "conversation_id": "uuid",
  "turn_id": "uuid",
  "request_id": "uuid", "generated_at": "ISO-8601",
  "state": "collecting",               // collecting | case_ready
  "reply": {
    "kind": "clarification",           // ver §4
    "text": "Ya ubiqué el local: … ¿vas a tener mesas para consumir en el local, o es solo para llevar? …",
    "notices": [],                     // avisos fijos del backend: mostrarlos destacados, antes del texto
    "citations": []                    // mismas citas que /assistant: [n] y [caso]
  },
  "quick_replies": [                   // OPCIONAL para el frontend: botones; la persona también puede escribir
    { "option_id": "1.5",   "label": "Con mesas para consumir en el local" },
    { "option_id": "1.5.3", "label": "Solo para llevar" }
  ],
  "missing": ["activity_choice"],      // qué falta (para la UI: progreso, deshabilitar acciones); no mostrar como texto
  "case_changed": true,
  "case": { /* respuesta completa de /territory (contract_version 1.2) */ },
  "warnings": ["ACTIVITY_CONFIRMATION_REQUIRED"],
  "execution": { "ai_used": true, "models": ["gemini-3.5-flash-lite"], "fallback": null },
  "trace": { "query_run_id": "uuid", "persistence_status": "stored", "latency_ms": 8930,
             "stages_ms": { "load": 20, "extract": 0, "evaluate": 7100, "state": 5, "reply": 1600, "save": 40 } }
}
```

- **`state`**: `collecting` mientras falten datos para evaluar el caso; `case_ready` cuando hay rubro y dirección evaluados. En `case_ready` la persona puede preguntar o cambiar datos ("¿y si tuviera mesas?", "¿y con 250 m²?"): el caso se vuelve a evaluar y llega con `case_changed: true`.
- **`case`**: solo viene cuando `case_changed` es `true`; si no, es `null` y el panel sigue mostrando el último. Tiene **exactamente el formato de `/territory`** ([API.md §3](API.md#3-post-apiv1territory)): mapa, parcela, compatibilidad y trámite se dibujan con los mismos componentes de hoy. Puede llegar con el caso todavía incompleto (ubicación resuelta pero rubro sin elegir, ejemplo 2): ya se puede dibujar el mapa.
- **`missing`**: `address`, `activity`, `activity_choice` (rubro ambiguo), `surface_m2` (solo cuando la superficie decide la vía de trámite).
- **`notices`**: textos fijos que no dependen de la IA (`CASE_ACTIVITY_NOT_CHOSEN`, `CASE_PROCEDURE_NOT_APPLICABLE`). Mostrarlos siempre.
- **Botones (`quick_replies`) opcionales.** No hace falta implementarlos: si la persona responde escribiendo ("para llevar", "tenemos mesas", "la gente se lo lleva"), el backend lo interpreta con los alias del catálogo o con la IA, y valida que la elección sea una de las opciones vigentes.
- **IA de respaldo.** Si el modelo principal de Gemini falla o llega a su tope diario, responde otro modelo (`GEMINI_BACKUP_MODEL`, con tope propio) y `warnings` incluye `AI_BACKUP_MODEL_USED`. No cambia nada para el frontend.
- **`execution.fallback`**: `"deterministic"` si la IA no estuvo disponible y el mensaje es genérico (lista lo que falta con los nombres oficiales). La conversación sigue funcionando igual.

## 4. `reply.kind`

| `kind` | Cuándo | Qué mostrar |
|---|---|---|
| `clarification` | Falta un dato o hay que elegir entre opciones | `text` + `quick_replies` como botones. La persona puede tocar un botón o escribir. |
| `case_result` | Se evaluó (o reevaluó) el caso | `text` (resumen con `[caso]`) + panel con `case`. |
| `answer` | Pregunta respondida con fuentes | `text` con `[n]`/`[caso]` enlazados a `citations` (mismas reglas que `/assistant`, [API.md §4](API.md#4-post-apiv1assistant)). |
| `no_evidence` | Las fuentes integradas no cubren la pregunta | `text` (fijo). No es un error. |
| `out_of_scope` | Pregunta ajena a la habilitación | `text`. |
| `message` | Saludo, agradecimiento o charla sin datos nuevos | `text`. |
| `unavailable` | IA o servicio no disponibles para responder preguntas (cuota, tope diario) | `text`; si viene `retry_after_seconds`, esperar antes de ofrecer reintentar. |

## 5. Recorrido de ejemplo (ejemplos 2 → 3 → 4)

1. *"quiero abrir una cafeteria en av corrientes 2500"* → `collecting` / `clarification`: ubica el local (mapa ya disponible en `case`) y pregunta mesas o para llevar, con dos botones.
2. *"Para llevar. El local tiene 40 m2"* (o el botón "Solo para llevar") → `case_ready` / `case_result`: rubro 1.5.3, compatible, Declaración Responsable Exprés.
3. *"¿Qué tengo que hacer después de que me autoricen el local?"* → `answer` con citas.

## 6. Otros endpoints y errores

- `GET /api/v1/chat/{conversation_id}` → turnos de la conversación y el último `case`, para restaurar el chat al recargar la página (guardar `conversation_id` en `sessionStorage`).
- HTTP: `404 CONVERSATION_NOT_FOUND`, `422` (mensaje vacío sin `choice`, más de 1000 caracteres, UUID inválido), `429` (límite por minuto; mismo esquema de `X-SGI-Client-IP` que el resto), `503 CHAT_DISABLED`.
- Errores de la dirección (no existe, fuera de CABA) **no** son HTTP de error: vuelven como `clarification` pidiendo corregirla.
- Tiempo de respuesta: 2–4 s en preguntas y hasta ~10 s cuando se evalúa el caso. Mostrar "escribiendo…".

`/territory` y `/assistant` siguen disponibles sin cambios.

## 7. Nuevo en `chat-1.1` (0.6.0, aditivo)

```jsonc
{
  "pending_checks": ["has_mezzanine", "location_type", "accessibility_compliant"], // datos del local sin declarar; NO bloquean case_ready
  "address_not_found": false,
  "case_fields": { "surface_m2": { "value": 40, "origin": "chat" }, "has_mezzanine": { "value": false, "origin": "form" } },
  "changes": [ { "field": "surface_m2", "before": 40, "after": 250, "origin": "chat" } ]
}
```

- **Un solo caso.** Lo que la persona dice en el chat y lo que carga en el formulario del expediente ([EXPEDIENTE.md](EXPEDIENTE.md)) escriben los mismos datos. Entre los dos, gana el último valor declarado; el cambio llega en `changes` para resaltarlo en el panel, con su origen (`chat`, `form`, `document`, `system`).
- **Datos del local.** Frases como "el local no tiene entrepiso", "está en una galería", "es un local a la calle", "es PH", "es accesible" se reconocen sin IA y reevalúan la vía (el caso llega con `case_changed: true`). `pending_checks` lista los que faltan; la IA decide cuándo y cómo preguntarlos.
- **`case`** trae también `case_requirements` y `variantes[].cost` (contrato `/territory` 1.3).
- **`GET /chat/{id}`** devuelve además `case_fields`.
- Con un expediente activo, la IA recibe su resumen (etapas, estados y códigos de observación, sin datos personales) y las preguntas al asistente se anteponen con el paso actual.
