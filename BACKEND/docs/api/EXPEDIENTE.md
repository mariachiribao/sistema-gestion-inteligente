# Expediente simulado — tramitación asistida (`case-files`, 0.6.0)

**Qué es.** Un ensayo del trámite **exprés (TAD N° 2228)** para el rubro **1.5.3** (alimentación para llevar). La persona carga datos y documentos **del kit de muestra**, la IA los lee y **las reglas deterministas deciden** qué está bien, qué revisar y qué impide presentar. Al "presentar" se generan certificados **marcados como SIMULACIÓN, sin validez oficial**. No se conecta con miBA, TAD ni AGIP.

**Un solo modelo de caso.** El expediente **es la conversación del chat** (`conversation_id`): comparte sus datos (superficie, datos del local) y su caso vigente. Lo que se carga en el formulario reevalúa el mismo caso que ve el panel, y el chat lo sabe (turno de sistema). El chat recibe el resumen del expediente (etapas, estados y códigos de observación), **nunca** nombres, DNI, CUIT, direcciones ni contenido de documentos.

Flujo declarativo (pasos, documentos, declaraciones, reglas y fuentes): `app/flows/ddrr_expres_1_5_3.v1.json`, público en `GET /api/v1/flows/ddrr_expres_1_5_3`. Cubre los 18 pasos de la guía del corpus (§1).

---

## 1. Endpoints

Todos, salvo el alta y el flujo, exigen el encabezado **`X-SGI-Case-Token`**. Grupo de límite `case_files` (30/min por IP o por usuario con el secreto del proxy).

| Método y ruta | Qué hace |
|---|---|
| `GET /api/v1/flows/ddrr_expres_1_5_3` | Definición del trámite (pasos con fuente, documentos, declaraciones, reglas, costo, derivaciones). |
| `POST /api/v1/chat/{conversation_id}/case-file` → `201` | Crea el expediente. Exige el caso listo (rubro y parcela). **Devuelve el `token` una sola vez**; se guarda solo su sha256. `409 CASE_FILE_EXISTS`, `409 CASE_NOT_READY`. |
| `GET /api/v1/case-files/{id}` | Vista completa (§2). |
| `PATCH /api/v1/case-files/{id}` | Titular, datos del local, superficie, declaraciones, checklist, confirmar o corregir lo leído (§3). |
| `POST /api/v1/case-files/{id}/documents` (multipart: `slot`, `file`) | Carga un documento **del kit** (PDF/PNG/JPG ≤ 4 MB). Se lee con IA y se descarta. |
| `DELETE /api/v1/case-files/{id}/documents/{slot}` | Quita un documento. |
| `POST /api/v1/case-files/{id}/submit` | Presentación simulada. `409 CASE_FILE_NOT_READY` con `blocking`, `missing`, `unconfirmed_documents`. |
| `DELETE /api/v1/case-files/{id}` → `204` | Cierra el expediente y borra sus datos. |

Errores propios: `403 CASE_FILE_FORBIDDEN` (token), `404 CASE_FILE_NOT_FOUND`, `410 CASE_FILE_EXPIRED` (72 h sin actividad), `413 FILE_TOO_LARGE`, `422 NOT_SAMPLE_DOCUMENT` ("usá el kit de muestra"), `422 WRONG_DOCUMENT_SLOT`, `422 UNSUPPORTED_FILE_TYPE`, `503 AI_UNAVAILABLE` / `AI_DAILY_LIMIT` (la lectura con IA no está disponible; el resto del expediente sigue), `503 CASE_FILES_DISABLED`.

`slot`: `dni`, `constancia`, `contrato`, `reglamento` (solo si el inmueble es PH).

## 2. Vista (`GET`, y respuesta de todos los cambios)

```jsonc
{
  "conversation_id": "uuid",
  "state": "A_in_progress",        // A_in_progress | B_in_progress | ready_to_submit | C_in_progress | completed | derived
  "notices": { "simulation": "SIMULACIÓN — sin validez oficial…", "documents": "No subas documentos reales…",
               "verification": "La IA … verifica legibilidad y consistencia, no autenticidad…" },
  "flow": { /* definición del flujo, sin las reglas */ },
  "cost": { "kind": "free", "label": "Gratuito", "basis": "Según la Ley Tarifaria vigente.", "source": { "code": "F-05", "ref": "…" } },
  "holder": { "kind": "humana", "nombre": "…", "apellido": "…", "dni": "…", "cuit": "…" },
  "case_fields": { "address": "…", "activity_code": "1.5.3", "surface_m2": 40, "has_mezzanine": false, "location_type": "ninguna", … },
  "case": { "activity": {…}, "location": {…}, "compatibility": {…}, "procedure_type_mapping": {…}, "case_requirements": {…} },
  "documents": {
    "contrato": {
      "title": "Contrato de locación (o escritura) del local",
      "read_by_ai": { "locatario": "…", "domicilio": "Av. Corrientes 2650", "superficie_m2": 40, "fecha_fin": "2029-09-30", … },
      "legible": true, "unreadable_fields": [], "corrections": {}, "confirmed": false,
      "address_check": { "status": "different", "smp": "…", "normalized": "…" }, "model": "gemini-…", "cached": true
    }
  },
  "declarations": { "DDJJ_RUBRO": { "text": "…", "source": {…}, "required": true, "accepted_at": null } },
  "stage_acks": { "C1": "2026-…" },
  "review": {
    "observations": [
      { "rule_id": "contract_address_same_parcel", "level": "block",
        "reason": "La dirección del contrato … es otra parcela (SMP …), no la del local consultado (SMP …).",
        "action": "Cargá el contrato del local consultado…", "document": "contrato", "origin": "rule",
        "source": { "code": "F-03", "ref": "Anexo I, art. 10 inc. 1 (datos de la unidad de uso)", "title": "Resolución N° 96/AGC/25 …" } }
    ],
    "steps": { "A4": { "status": "block", "rules": [...], "documents_to_confirm": ["contrato"] } },
    "ready_to_submit": false, "blocking": 1, "missing": 3, "review": 0, "unconfirmed_documents": ["contrato"], "derived": false
  },
  "derivation": null,               // si la vía no aplica: CON_PLANO o PERSONA_JURIDICA, con enlace oficial
  "submission": null,               // tras presentar: número SIM-2228-…, certificados simulados y texto del QR
  "kit": { "items": [{ "id": "contrato_ok", "file": "contrato_ok.pdf", "slot": "contrato", "description": "…", "has_intentional_error": false }],
           "persona": { "nombre": "María", "apellido": "Ejemplo Muestra", "dni": "11111111", "cuit": "27-11111111-7" }, "kit_only": true },
  "expires_in_hours": 72
}
```

**Semáforo** (`level`): `ok`, `review` (a revisar; no impide presentar), `block` (impide presentar), `missing` (falta un dato o un documento). Cada observación cita su fuente. Estado de paso (`steps.*.status`): `ok`, `review`, `block`, `pending`, `to_confirm` (hay que confirmar lo leído), `info` (paso informativo), `done` (checklist).

**Presentar** requiere: ninguna observación `block` ni `missing` y todos los documentos cargados confirmados.

## 3. `PATCH`

```json
{
  "holder": { "kind": "humana", "nombre": "María", "apellido": "Ejemplo Muestra", "dni": "11111111", "cuit": "27111111117" },
  "surface_m2": 40,
  "premises": { "has_mezzanine": false, "location_type": "ninguna", "accessibility_compliant": true,
                "sells_excluded_products": false, "requires_specific_regime": false, "is_ph": false },
  "declarations": { "DDJJ_RUBRO": true },
  "stage_acks": { "C1": true },
  "documents": { "contrato": { "corrections": { "domicilio": "Av. Corrientes 2500" }, "confirm": true } }
}
```

- `surface_m2` y `premises` son **los mismos datos del caso** que usa el chat: se reevalúa la elegibilidad y la conversación registra "dato actualizado desde el formulario". Entre chat y formulario gana el último valor; el cambio queda en `changes` del chat.
- `documents.*.corrections`: si la IA leyó mal un campo, la persona lo corrige; las reglas usan lo confirmado. Lo corregido queda marcado.
- Después de presentar solo se acepta `stage_acks` (etapa C).

## 4. Reglas (deciden) e IA (lee)

| Regla | Qué compara | Nivel | Fuente |
|---|---|---|---|
| `dni_number_matches_holder` / `dni_name_matches_holder` | DNI leído vs declarado | block / review | F-03 art. 10 inc. 1 |
| `cuit_check_digit` | dígito verificador (módulo 11) | block | regla del equipo (no normativa) |
| `constancia_cuit_matches_holder` / `cuit_contains_dni` | CUIT de la constancia vs titular | block / review | F-05 paso 3 / equipo |
| `constancia_activity_gastronomic` | actividad de la constancia | review si no reconoce | **lista del equipo, no oficial** |
| `contract_tenant_is_holder` | locatario = titular | block | F-03 art. 10 inc. 1 |
| `contract_address_same_parcel` | **SMP** de la dirección del contrato (USIG) vs SMP del caso | block | F-03 art. 10 inc. 1 |
| `contract_in_force` | fecha de fin ≥ hoy | block | F-03 art. 10 inc. 1 |
| `contract_surface_consistent` | m² del contrato vs declarados y vs máximo efectivo | block / review | F-03 art. 10 y 23 a) |
| `contract_mezzanine_consistent` | el contrato describe un entrepiso | block | F-03 art. 23 a) |
| `ph_regulation_present` / `ph_regulation_review` | reglamento si es PH; siempre a revisar | missing / review | F-03 art. 10 inc. 1 |
| `use_compatible` | Cuadro de Usos 3.3 para la parcela | según estado | F-01 |
| `express_*` | condiciones del art. 23 a): superficie (máx. efectivo = mín(200, Cuadro 3.3)), entrepiso, ubicación, accesibilidad, productos, régimen, catalogado, área especial | block / missing / review | F-03 art. 23 a) |

La IA (Gemini multimodal) devuelve JSON con los campos y si se pudieron leer. **No aprueba ni rechaza.** Solo se aceptan archivos del kit (lista blanca por sha256, `CASE_FILES_KIT_ONLY=true`); cada lectura se guarda por hash (`document_extractions`) y no se repite; cada lectura nueva cuenta en el tope diario del modelo.

## 5. Retención y datos

- Los archivos **no se guardan**: se procesan en memoria. Se guarda lo leído (de documentos ficticios del kit) y lo confirmado.
- El expediente vence a las **72 h sin actividad** (`expires_at`). Purga perezosa al crear otro expediente y `scripts/cleanup_cache.py` (manual). `DELETE` lo borra al instante.
- Token: 32 bytes aleatorios, entregado una vez; en la base solo su sha256; comparación en tiempo constante.

## 6. Kit de muestra

`sample_kit/` (generado con `scripts/build_sample_kit.py`, copiado a `FRONTEND/app/public/kit/`). Persona y local ficticios, marca "MUESTRA FICTICIA", sin logos ni formato oficial. Errores a propósito: `constancia_cuit_distinto`, `contrato_otra_direccion`, `contrato_vencido`, `contrato_entrepiso_240m2`. Evaluación con Gemini real: `python -m scripts.eval_extraction` (25/11/2026: 24/24 campos, 5/5 errores detectados, p50 4,7 s).
