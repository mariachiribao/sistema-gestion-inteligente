# Seguridad y privacidad

Controles implementados, uso de IA con el plan gratuito de Gemini y checklist antes de abrir el servicio al público.
Variables mencionadas → [OPERACION.md §2](../OPERACION.md#2-configuración-variables-de-entorno).

---

## 1. Estado

El backend corre en **staging** (Render Free) para el equipo y las demos. **No hay autenticación**: es aceptable para una demo controlada y **bloqueante** antes de exponerlo al público (§4). La autenticación recomendada es OIDC/OAuth institucional (p. ej. miBA si se obtiene acceso), validando issuer, audience, firma y expiración; no un sistema casero de usuarios.

## 2. Controles implementados

**API**
- Validación de entrada con límites de longitud; los errores 422 no devuelven el valor ingresado.
- `X-Request-ID` validado como UUID y devuelto en cada respuesta; errores con formato único y sin trazas internas.
- Headers: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Permissions-Policy`.
- CORS con orígenes explícitos (`CORS_ORIGINS`), sin credenciales; `TrustedHostMiddleware` con `ALLOWED_HOSTS`.
- **Rate limiting** en memoria por IP y grupo de rutas (`RATE_LIMIT_*`) con `429` + `Retry-After`. La IP sale de la conexión o, detrás de proxies confiables, de `X-Forwarded-For` contando `TRUSTED_PROXY_HOPS` desde la derecha: las entradas que controla el cliente se ignoran. Alcance: un proceso (con réplicas, pasar a Redis).
- **Usuarios detrás del frontend:** las llamadas de los *server actions* llegan desde la IP de Cloudflare. Con `FRONTEND_PROXY_SECRET` (secreto compartido, ≥ 32 caracteres), el servidor del frontend envía `X-SGI-Proxy-Token` y la IP real en `X-SGI-Client-IP`, y el límite se aplica por usuario. El token se compara en tiempo constante, la IP se valida, y sin el secreto correcto el encabezado se ignora. Rotar el secreto = cambiarlo en Render y en Cloudflare a la vez.
- Swagger/ReDoc deshabilitados por defecto (`DOCS_ENABLED=false`); `/ready` no expone el esquema en producción; `/queries` retirado (410).
- Semáforos y timeouts para USIG y la IA; reintentos limitados solo ante errores transitorios.

**Expediente simulado (0.6.0)** — [EXPEDIENTE.md](EXPEDIENTE.md)
- Token propio por expediente (`X-SGI-Case-Token`): 32 bytes aleatorios, entregado una sola vez, guardado como sha256 y comparado en tiempo constante. El `conversation_id` solo no da acceso a los datos del titular (mitiga R10 para el expediente; el chat sigue sin autenticación).
- **Solo documentos del kit de muestra** (`CASE_FILES_KIT_ONLY=true`, lista blanca por sha256): ningún documento real llega a Gemini (plan gratuito) ni a la base. La UI avisa "No subas documentos reales".
- Los archivos se procesan en memoria y se descartan; límite de 4 MB (413 antes de leer el cuerpo), tipo por *magic bytes* (PDF/PNG/JPG).
- Vencimiento a las 72 h sin actividad, purga perezosa y `scripts/cleanup_cache.py`; `DELETE` borra al instante.
- El chat recibe solo el resumen del expediente (etapas, estados, códigos de regla y fuentes), sin nombre, DNI, CUIT, direcciones ni contenido de documentos (test `test_summary_for_the_chat_has_no_personal_data`).
- Logs de la extracción sin contenido: solo modelo, tipo MIME, tamaño y latencia.

**Base de datos (Supabase)**
- RLS habilitado en las 27 tablas de `public`, sin políticas: `anon` y `authenticated` no ven filas.
- `anon`/`authenticated` **sin ningún privilegio** sobre tablas, secuencias y funciones de `public`, ni en los objetos futuros creados por `postgres` (migración `20261118100000_security_hardening`). `TRUNCATE`, que RLS no cubre, también quedó revocado.
- El backend se conecta como `postgres` por el pooler en modo sesión; la API REST de Supabase (PostgREST) no se usa.
- Cambios de esquema solo por migraciones versionadas, con dry-run y respaldo (ver [OPERACION.md §4](../OPERACION.md#4-base-de-datos-y-migraciones)).
- **Pendiente manual:** quitar `public` de *API → Exposed schemas* en el panel de Supabase (capa adicional).

**Secretos**
- `.env` y `.env.*` fuera de Git (salvo `.env.example`); en Render, secretos con `sync: false`.
- `GEMINI_API_KEY` es `SecretStr`: no aparece en `repr`, logs ni respuestas (hay un test); `scripts/check_ai.py` solo informa su largo.
- Los respaldos y volcados de la base se guardan **fuera del repositorio**.
- Nunca usar claves de Supabase ni de IA en variables públicas del frontend (`NEXT_PUBLIC_*`, `VITE_*`).

**Trazabilidad**
- Cada consulta queda en `query_runs` (entrada, respuesta, modo) con su evidencia en `query_evidence` (reglas y versiones de fuente usadas).
- Logs por request con método, ruta, status, duración y `request_id`; sin cuerpos de request.

## 3. IA: Google Gemini (plan gratuito)

**Condición del plan gratuito.** La página de precios de la Gemini API (nov. 2026) indica *"Content used to improve our products"*: **Google puede usar prompts y respuestas para mejorar sus productos**. En el plan pago no. Mientras se use el plan gratuito, se aplica **minimización de datos**:

| Se envía a Gemini | No se envía nunca |
|---|---|
| Texto de la consulta del usuario (intérprete) | `request_id`, `query_run_id`, IP, headers, cookies |
| Pregunta de seguimiento + historial acotado (≤ 10 turnos) | `DATABASE_URL`, claves, nombres de tablas o SQL |
| Contexto mínimo del caso: rubro, compatibilidad, mixtura, barrio/comuna, trámite | Coordenadas exactas, SMP y dirección completa (salvo que el usuario los escriba en su pregunta) |
| Fragmentos públicos del corpus normativo (fuentes oficiales) | Datos de otros usuarios o de `query_runs` |

Otras medidas:
- **La IA no es fuente de verdad.** Los datos territoriales salen del flujo determinista y los normativos de fragmentos recuperados con cita; sin evidencia se responde `no_evidence` y no se llama al LLM.
- La pregunta y los documentos van **delimitados como datos**, nunca como instrucciones (mitiga *prompt injection*); las citas `[n]` se validan en el backend; las menciones del intérprete se validan contra el texto original.
- **Logs sin contenido:** solo modelo, código, intento y duración (`gemini_call …`); hay un test que lo verifica.
- Un 429 (cuota agotada) no se reintenta en el mismo modelo: pasa al siguiente de la cadena o se responde "no disponible, reintentá más tarde".
- **Redacción de datos personales:** DNI, CUIT/CUIL, teléfonos y correos se reemplazan (`[número]`, `[correo]`) antes de embeber, enviar a Gemini o guardar la pregunta, tanto en el asistente como en el intérprete.
- **La conversación se guarda en el servidor:** el asistente no acepta historial del cliente (evita turnos del asistente falsificados).
- **Tope diario propio** (`ASSISTANT_DAILY_LLM_LIMIT`) para que unos pocos usuarios no agoten la cuota del proyecto.
- La interfaz debe avisar que el asistente es orientativo y que no se ingresen datos personales.

## 4. Antes de abrir al público (checklist)

**Obligatorio antes de una demo compartida**
- [ ] `check_db.py` en verde y smoke `PASS` con `trace.persistence_status=stored` contra la base del entorno.
- [ ] `ALLOWED_HOSTS` con el hostname real; `CORS_ORIGINS` solo con los orígenes del equipo; `DOCS_ENABLED=false`.
- [ ] `TRUSTED_PROXY_HOPS=1` verificado en Render (el 429 afecta solo a la IP que excede el límite).
- [ ] `FRONTEND_PROXY_SECRET` cargado en Render y en Cloudflare, y el frontend enviando `X-SGI-Client-IP` (si no, todos los usuarios comparten el límite).
- [ ] `RAG_ENABLED=true` solo con el corpus ingerido y todos los fragmentos embebidos; límites de Gemini revisados en AI Studio y `check_ai.py` en `PASS`.
- [ ] Sin `.env`, claves ni URLs con contraseña en Git, logs, documentación o bundle del frontend (incluye la rotación de los tokens filtrados del frontend).
- [ ] La UI no presenta un rubro provisional como definitivo ni la compatibilidad como aprobación legal; fuentes, versiones y advertencias visibles.

**Obligatorio antes del acceso público general**
- [ ] Autenticación institucional y autorización si aparecen endpoints administrativos.
- [ ] Rate limiting compartido (Redis) si hay más de una réplica; límites de tamaño de request en el proxy.
- [ ] Política de retención y borrado para `query_runs`, `query_evidence` y la caché USIG; definir qué datos de consulta se persisten.
- [ ] Decidir el plan de Gemini (pago, sin uso de datos para entrenamiento) o documentar la minimización en la política de privacidad.
- [ ] Monitoreo de errores y disponibilidad; consulta de logs por `request_id`.
- [ ] Backups/PITR de Supabase probados con una restauración.
- [ ] `pip-audit` en CI y dependencias fijadas (lockfile).
- [ ] Pruebas de concurrencia, timeouts, caída de USIG, caída de la base y arranque en frío.
- [ ] Licencias y atribución de cada fuente; procedimiento de actualización de datasets y normativa (fuente, fecha de corte, responsable, validación, rollback).
- [ ] Pruebas de punta a punta y de regresión contra fuentes oficiales; release candidate con limitaciones documentadas.

**No hacer:** guardar contraseñas en el backend, activar logs de SQL completos en producción, registrar cuerpos de consultas por defecto, exponer la base o la IA directamente al navegador, ni confiar en el texto del LLM como fuente de verdad.
