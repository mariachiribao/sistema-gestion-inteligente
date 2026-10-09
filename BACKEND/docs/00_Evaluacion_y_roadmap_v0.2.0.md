# SGI — Evaluación del backend y plan de cierre de v0.2.0

**Fecha de revisión:** 8 de octubre de 2026  
**Base revisada:** `BACKENDv0.2.0.zip`, `Sistema de Gestión Inteligente - TECBA.pdf` y los documentos internos del backend.  
**Objetivo:** cerrar un vertical slice determinista, sin IA, listo para integrar con el FrontEnd y demostrar una respuesta trazable desde la consulta inicial.

## 1. Dictamen ejecutivo

**Recomendación: avanzar, pero no declarar v0.3.0 terminada todavía.** Hay una base técnica aprovechable: FastAPI, servicios separados, repositorios, PostGIS, integración de geocodificación USIG, un evaluador de usos urbanísticos, un `QueryContext` tipado y un contrato propuesto para `/territory`. El trabajo pendiente no es reescribirlo: es alinear contrato y código, hacer reproducible la instalación, cerrar los casos deterministas de actividad/normativa, asegurar datos de trámites y demostrar todo el camino con pruebas.

El cuello de botella principal no es el mapa: es que **contrato, estado real del paquete, reglas normativas y datos de trámites aún no están suficientemente cerrados como una sola experiencia verificable**. El GET `/api/v1/territory` actual recibe SMP/coordenadas y devuelve la estructura interna del servicio; el contrato documentado propone una respuesta pública canónica basada en dirección, con estado de resolución, ubicación, parcela, administración, urbanismo, advertencias y fuentes. El agregador `/api/v1/queries` ya puede operar sin generar respuesta de IA, pero exige que actividad y pregunta lleguen por separado, y por defecto no incluye geometría en la resolución territorial.

El paquete recibido además no es reproducible desde cero tal como está distribuido: faltan archivos de instalación y un SQL raíz que ciertos scripts/tests esperan. En una corrida de pruebas de la copia recibida, excluyendo los tests que no pueden coleccionar por el SQL ausente y el test que requiere conexión Supabase, resultaron **19 aprobados y 9 fallidos**; hay fallos de contrato de migraciones y pruebas de resolución SMP desalineadas con la interfaz actual del repositorio. Esto no permite afirmar que el backend desplegado esté caído, pero sí que el ZIP entregado no pasa actualmente una validación limpia.

### Decisión de alcance para v0.3.0

El flujo determinista no debe intentar reemplazar a una IA por un parser universal de lenguaje natural. Para esta versión, la opción más robusta es que Front envíe `question`, `activity` y `address` como campos separados (la actividad puede proceder de selección/autocompletado con aliases controlados). La consulta original se conserva para contexto y trazabilidad. Si solo se recibe texto libre, una gramática acotada puede extraer un subconjunto del caso piloto, pero deberá devolver ambigüedad y pedir precisión en vez de adivinar.

## 2. Definición de terminado

Una persona introduce una actividad y una dirección; el sistema, sin invocar modelos de IA:

1. valida los campos y normaliza la actividad contra un catálogo y aliases aprobados;
2. geocodifica la dirección mediante USIG/caché, conservando si vino de caché;
3. resuelve una parcela canónica por SMP y/o relación espacial PostGIS inequívoca;
4. recupera barrio/comuna, mixturas, distritos especiales y reglas del Código Urbanístico disponibles;
5. evalúa compatibilidad usando reglas estructuradas, condiciones conocidas y datos explícitos del usuario; nunca inventa una superficie, frente o ancho de calle faltante;
6. recupera los procedimientos, requisitos, documentos y pasos solo si existen y están cargados/versionados;
7. compone una `QueryResponse` canónica para Front con estados parciales, advertencias, geometría opcional, resultados por sección y procedencia;
8. identifica versiones/fechas/checksums disponibles y deja claro qué fuente respalda cada bloque;
9. responde de forma estable para la misma entrada y el mismo snapshot de datos;
10. pasa pruebas de contrato y de extremo a extremo sin llamar a Ollama/LLM.

**No forma parte de este corte:** interpretación universal de cualquier frase, RAG, generación de respuestas, actualizaciones automáticas completas, cobertura universal de actividades/trámites ni afirmar habilitabilidad oficial. La evaluación urbanística debe presentarse como orientación preliminar basada en la versión de datos cargada, no como certificado ni decisión administrativa.

## 3. Estado observado del backend

| Área | Estado observado en el paquete | Juicio para v0.3.0 |
|---|---|---|
| FastAPI y servicios | Existen rutas para health/ready, geocoding, territory, evaluación y queries. | Base reutilizable. |
| Geocodificación | Integración USIG, caché y recuperación de SMP implementadas. Hay tests de helpers y el test de SMP falla por diferencia entre mock y API del repositorio. | Corregir y validar errores/casos límite. |
| `/territory` | `GET` por SMP o latitud/longitud; respuesta interna de `TerritoryService`. Hay contrato propuesto v1 más rico. | P0: alinear con contrato público; conservar GET como alias temporal si hay consumidores. |
| Agregador de consulta | `QueryRequest` acepta `question`, `activity`, `address`, medidas y flags de retrieval/generación. `generate_answer` y `retrieve_evidence` son `false` por defecto. | Reutilizar como orquestador determinista, sumar control explícito de geometría y estados/errores. |
| Contrato compartido | Existe `QueryContext`/`QueryResponse` con consulta, actividad, ubicación, territorio, procedimientos y fuentes. | Mantenerlo como estructura integrada; evitar contratos paralelos incompatibles. |
| Base/PostGIS | Hay esquema con parcelas, reglas, distritos, actividades, alias, fuentes/versiones/recursos y procedimientos. | Verificar migraciones canónicas y poblamiento real; no asumir datos vivos desde el ZIP. |
| Catálogo de actividades | Hay actividades y un repositorio de aliases; el seed revisado no muestra aliases de lenguaje corriente; el proceso de ingesta crea al menos el nombre oficial. | Cargar y probar aliases curatoriales para el piloto, incluida “cafetería”. |
| Evaluador de usos | Existe lógica determinista de evaluación y parsing de reglas. | Revisión de paridad semántica con Cuadro 3.3 antes de confiar en resultados. |
| Datos de trámites | Hay tablas/repositorio/modelos para procedimientos, requisitos, documentos y pasos. En las migraciones vigentes revisadas no encontré seed de esos registros. | Bloqueante para una orientación completa si la BD real no los contiene. Comprobar primero y curar/cargar solo faltantes. |
| Proveniencia | Existen `sources`, `source_versions`, `source_resources`, versiones y checksum para el paquete del Cuadro 3.3. | Extender el DTO y usar fechas/recursos efectivamente disponibles; no inventar frescura. |
| Instalación y migraciones | El ZIP no incluye `requirements.txt`/`pyproject.toml`/`.env.example` ni el `SGI_SCHEMA_MVP_FINAL.sql` raíz referido por script/tests; hay dos árboles de migraciones que no concuerdan con algunos tests/docs. | P0 antes de afirmar que otra persona puede reproducir y validar el estado. |
| Versionado documental | El nombre del ZIP es v0.2.0, pero README/config conservan 0.1.0. | Corregir una sola fuente de versión antes de publicar v0.3.0. |

**Límite de esta evaluación:** se inspeccionaron archivos y tests empaquetados, no se conectó a una base productiva ni se verificó disponibilidad real de USIG en vivo. Debe validarse en el entorno del equipo el número y vigencia de las filas de parcelas/reglas y el contenido de trámites.

## 4. Hallazgos prioritarios y riesgo

### P0 — Resolver antes de avanzar funcionalmente

1. **Reproducibilidad rota del paquete.** Elegir una única estrategia de instalación y una fuente canónica de migraciones. Reparar el entrypoint de migración o retirar el script/documentación que apunta a un SQL ausente; versionar dependencias y `.env.example` sin secretos; actualizar tests que suponen un árbol distinto. No ejecutar reset destructivo sobre datos existentes.
2. **Contrato territorial divergente.** Implementar `POST /api/v1/territory` con el DTO documentado. Mantener `GET /api/v1/territory?smp=...` como adaptador deprecated hasta confirmar que no hay consumidor. El contrato debe salir en `/openapi.json` y coincidir con fixtures/mocks de Front.
3. **Datos oficiales y casos de trámites.** Auditar conteos por tablas y por `source_version_id`. Si procedimientos/requisitos/pasos no existen, la v0.3 puede demostrar territorio y compatibilidad, pero no debe venderse como camino completo de trámites hasta cargar una selección piloto respaldada por fuente oficial.
4. **Prueba determinista repetible.** Añadir pruebas que prueben explícitamente que `generate_answer=false` y `retrieve_evidence=false` no invocan Ollama ni generan texto libre.

### P1 — Resolver para confiar en el resultado

5. **Semántica del Cuadro de Usos.** Hay diferencias aparentes entre el evaluador Python y la demo en valores `SA`, códigos con sufijo `B` y `AMP12`. La demo debe usarse como referencia de comportamiento visual y de regresión, no como verdad legal. Verificar cada semántica contra la fuente normativa y representar condiciones `OR`/alternativas de forma explícita.
6. **Aliasing de actividad.** Mapear términos del usuario a IDs del catálogo sin coincidencia difusa silenciosa. Guardar el texto original, canonical ID, alias elegido y estado del mapeo. Si “cafetería” tiene más de una interpretación, solicitar selección o devolver `ACTIVITY_AMBIGUOUS`.
7. **Geometría y ambigüedad espacial.** No usar `LIMIT 1` sin detectar varias parcelas elegibles. Si hay más de una coincidencia (por ejemplo, punto en borde), devolver `partial` y warning; reservar `resolved` para una identidad inequívoca. La geometría pública debe ser únicamente la parcela seleccionada en GeoJSON EPSG:4326.
8. **Procedencia útil.** Cada fuente/sección debe poder indicar versión, editor, URL canónica y la fecha disponible. Distinguir fecha de publicación/vigencia de `retrieved_at` (momento de descarga). No llamar “actualizado” a un dato si se desconoce la fecha del origen.

### P2 — Pulido después del camino completo

9. Normalizar todos los errores bajo `{error: {code, message, request_id}}`; no filtrar `usig_raw`, SQL, stack traces o credenciales al DTO público.
10. Normalizar versión y documentación de ejecución; excluir archivos temporales de Supabase del ZIP de distribución.
11. Añadir observabilidad mínima: request_id, fuente/versión consultada, duración por componente, status parcial y causas, sin registrar secretos ni datos personales innecesarios.

## 5. Arquitectura objetivo

```text
Frontend
  └─ POST /api/v1/queries (consulta + actividad canónica/alias + dirección + datos opcionales)
       ├─ Resolver actividad (catálogo + aliases, determinista)
       ├─ GeocodingService (USIG + cache) ──> coordenadas/SMP
       ├─ TerritoryService + TerritoryRepository (PostGIS)
       │    └─ parcela + geometría opcional + barrio/comuna + mixturas/distritos
       ├─ UrbanEvaluationService (reglas versionadas + entradas explícitas)
       ├─ ProcedureService/Repository (procedimientos curados/versionados)
       ├─ SourceRepository (proveniencia y estado de fuentes)
       └─ QueryContext / QueryResponse (respuesta integrada, sin LLM)
```

Responsabilidades: `/territory` describe la resolución territorial, no decide permisos ni trámites. `/queries` integra actividad, territorio, evaluación y procedimientos. Los endpoints especializados (`/geocoding`, `/territory`, `/territory/evaluate`) sirven para depurar/consultar capacidades independientes; Front debe tener un único endpoint de orquestación para el camino feliz, a fin de evitar relaciones diferentes o múltiples reglas en el cliente.

### Catálogo mínimo de fuentes para este slice

| Familia/fuente | Papel | Estado que hay que registrar |
|---|---|---|
| USIG geocodificación/reverse | Convertir dirección en coordenadas/SMP, con posible caché. | Proveedor, timestamp de consulta/cache, advertencia y fuente de respuesta. No fabricar “versión de dataset” si la API no la ofrece. |
| Parcelas/administrativo CABA (dataset local/PostGIS) | Identidad canónica SMP/partida, polígono, barrio/comuna. | Fuente oficial de origen, snapshot, checksum, CRS y fecha de extracción si existen. |
| Código Urbanístico / Cuadro 3.3 | Mixturas y códigos/condiciones de usos. | Snapshot `cuadro_3.3_2024-12-31` está marcado ingested; no debe presentarse automáticamente como norma vigente definitiva. |
| Trámites/procedimientos oficiales (requerido para el camino completo) | Procedimientos, requisitos, documentos y pasos. | Fuente oficial por procedimiento, fecha y relación actividad-procedimiento; si no está curado, reportar ausente. |
| BA Data comunas/barrios u otra capa contextual | Contexto administrativo adicional si se presenta como bloque distinto. | Mantener su origen separado del dataset de parcelas/Código, para que “tres fuentes” signifique tres orígenes reales y no tres tablas derivadas. |

La selección final debe reflejar los orígenes reales cargados en base. No contar el mismo ZIP repetido en varias tablas como fuentes independientes. Si la evaluación de TECBA pide tres fuentes y el flujo también requiere trámites, conviene documentar al menos tres fuentes efectivamente consumidas y además la fuente administrativa de los trámites.

## 6. Plan de ejecución recomendado: PR pequeños y verificables

### PR-0 — Estado reproducible y baseline de pruebas (bloqueante)

- Definir si la cadena de migraciones que manda es `supabase/migrations` o un baseline SQL único. Eliminar duplicidad/conflicto o documentar el propósito de cada árbol.
- Añadir manifiesto de dependencias realmente usado (`pyproject.toml` + lock, o `requirements.txt`) y `.env.example` seguro.
- Reparar `scripts/migrate.py`, tests de contrato de migraciones y la ruta del SQL base; eliminar referencias muertas.
- Corregir los fakes de `test_smp_resolution.py` o la interfaz que realmente debe soportarse; no alterar la lógica para acomodar un mock obsoleto sin comprobar intención.
- Criterio de salida: instalación limpia en entorno nuevo, migración desde cero y suite automatizada documentada; tests que requieren servicios externos se marcan explícitamente como integración.

### PR-1 — Congelar y publicar el contrato de `/territory`

- Acordar y versionar el contrato de `POST /api/v1/territory` (ver Anexo 1).
- Implementar modelos Pydantic de request/response y un mapper de la estructura interna al DTO público.
- Asegurar que address es obligatorio para el flujo público, que el estado puede ser `resolved` o `partial`, y que una falta de reglas no se confunde con “uso no permitido”.
- Mantener el GET anterior como alias deprecated si tiene consumidores; planificar su retiro después de la integración de Front.
- Estandarizar errores HTTP y ocultar el payload crudo de USIG.
- Criterio de salida: Swagger, mocks, pruebas y respuesta real tienen la misma forma.

### PR-2 — Resolver actividad y validar el motor normativo

- Definir el conjunto del piloto: al menos una actividad y un alias ciudadano aprobado para “cafetería”.
- Crear/migrar aliases con origen/estado y política de selección determinista; si no existe match único, no continuar con una actividad inventada.
- Auditar `parse_use_rule` / `evaluate_activity` frente a reglas oficiales: `SI`, `NO/NPC`, `C`, `SCPC`, `SA`, `B`, `AMP12`, múltiples mixturas y distritos especiales.
- Incorporar campos de límite estructurados al seed/ingesta cuando sean realmente aplicables: límites de superficie, frente y ancho de calle. Evitar que una condición guardada solo como texto se presente como evaluada.
- No aplicar supuestos de la demo (p. ej. seleccionar la mixtura “más favorable”) sin validar que es semánticamente correcto para el parcelario y la normativa real.
- Criterio de salida: unit tests puros y golden cases revisados por el equipo de datos/normativa; un dato faltante produce `conditional/insufficient_data`, nunca una certeza falsa.

### PR-3 — Cerrar el agregador determinista y geometría para Front

- Reutilizar `/api/v1/queries` como camino feliz, con `generate_answer=false` y `retrieve_evidence=false`.
- Incorporar `include_geometry` (o una política clara por endpoint) a la request del agregador y pasarlo hasta `TerritoryService`; no usar geometría en cada consulta si el Front no la necesita.
- Asegurar que `context.actividad`, `context.ubicacion`, `context.territorio`, `context.procedimientos` y `context.fuentes` se completan con un mismo request_id y `status` global con razones parciales.
- Añadir procedencia por bloque o resultado para que el Front pueda vincular mixtura, regla y procedimiento a su fuente.
- Criterio de salida: una sola llamada Front muestra el mapa, la evaluación y los procedimientos disponibles sin orquestación duplicada en cliente.

### PR-4 — Poblar y probar trámites del caso piloto

- Auditar datos reales primero con conteos por tabla/versiones.
- Si faltan, obtener una fuente oficial accesible, registrar snapshot/URL/checksum y transformar procedimientos, requisitos, documentos, pasos y reglas de vinculación a actividad de manera revisable.
- No inventar “camino feliz” por intuición. Cada paso debe tener respaldo y orden definido; separar requisitos obligatorios, condicionales y recomendaciones.
- Definir el comportamiento cuando no hay procedimiento: respuesta parcial y `PROCEDURES_UNAVAILABLE` (o código pactado), sin lista vacía ambigua para el usuario.
- Criterio de salida: la actividad piloto devuelve un procedimiento con requisitos/docs/pasos, o la interfaz declara claramente que ese bloque no pudo resolverse y por qué.

### PR-5 — End-to-end, regresión y release de v0.3.0

- Casos fijos con fuente de verdad conocida: dirección piloto, dirección alternativa, parcela sin reglas, actividad alias, actividad ambigua, límites faltantes, borde espacial y proveedor no disponible.
- Verificar las fuentes originales y que las salidas sean reproducibles para el mismo dataset.
- Comprobar explícitamente que no se invocan clientes LLM en los tests deterministas.
- Probar response contract en `/openapi.json`, CORS y manejo de geometría en Front/mocks.
- Documentar limitaciones y datos snapshots; corregir versión de aplicación/release notes.
- Criterio de salida: todos los gates de la matriz del Anexo 2 están verdes y el demo usa el backend real, no un mock silencioso.

## 7. Criterios de aceptación de v0.3.0

1. Reproducción: proyecto instalable desde el ZIP/documentación, variables de entorno descritas y migraciones aplicables de manera consistente.
2. Contrato: request/response de `/territory` y `/queries` tipados, versionados y alineados con OpenAPI.
3. Determinismo: con una misma entrada, versión de fuentes y BD, los campos estructurados son iguales; sin llamadas a IA.
4. Actividad: alias aprobado resuelve a una única actividad; falta/ambigüedad se comunica explícitamente.
5. Ubicación: USIG/cache da coordenadas y, cuando se puede, SMP; parcela resuelta por dato canónico. Múltiples coincidencias no se eligen al azar.
6. Urbanismo: mixturas, distritos y reglas coinciden con fuente y test de referencia; restricciones desconocidas no se rellenan con suposiciones.
7. Trámites: los datos del piloto existen, están trazados y tienen pasos/requisitos/documentos, o el estado parcial informa la carencia sin simular un camino completo.
8. Mapa: geometría es GeoJSON válida de la parcela correcta con CRS documentado; sin geometría se devuelven pin/coordenadas y warning.
9. Fuentes: cada bloque sustancial puede atribuirse a su fuente/versionado disponible; se distingue publicación/vigencia de recuperación.
10. Errores: dirección inválida, no encontrada, proveedor caído, sin parcela, sin regla y sin trámite producen respuestas diferenciadas, sin filtrar detalles internos.
11. Testing: suite unitaria + contract + E2E determinista pasa en un entorno conocido; proveedores externos se mockean en unit tests y se prueban aparte en integración.
12. Alcance comunicable: se documenta que es orientación preliminar y que el snapshot del Cuadro de Usos cargado es el etiquetado en los metadatos, no una garantía automática de vigencia legal.

## 8. Riesgos y mitigaciones

- **Snapshot normativo desactualizado o discutible:** mostrar fecha/estado, obtener validación del origen y evitar lenguaje categórico.
- **Alias equivocado:** catálogo pequeño y revisado, match exacto/alias; pedir aclaración en vez de similitud silenciosa.
- **Punto en el límite entre parcelas:** detectar candidatos múltiples y retornar parcial; no ocultarlo con un `LIMIT 1`.
- **Procedimientos ausentes:** auditar DB real al inicio del PR-4; el alcance “completo” queda bloqueado hasta tener fuente y filas suficientes.
- **Contrato cambiante durante integración:** freeze de contrato al inicio del PR-1 y mock de Front versionado.
- **Demo hardcodeada confundida con fuente legal:** conservarla como comparador de UX/salida y set de regresión, no como implementación normativa autoritativa.

## 9. Decisiones que debería cerrar el equipo

1. ¿El camino oficial de front será `POST /api/v1/queries` como agregador y `/territory` solo para consultas territoriales independientes? Recomendación: sí.
2. ¿Qué fuente/carga de procedimientos es oficial y está disponible para el piloto? Es el mayor dato funcional a confirmar.
3. ¿Qué actividad oficial del catálogo representa “cafetería” y qué alias se aprueba? Recomendación: mapearlo expresamente y guardar la decisión.
4. ¿Qué alcance tiene el campo `geometry` y quién necesita usarlo? Recomendación: parcela únicamente y solicitud explícita en el agregador.
5. ¿Qué versión normativa se considera válida para la demo? El seed identificado está etiquetado como Cuadro 3.3 de 2024-12-31 y status `ingested`; confirmar antes de presentarlo como vigente.

## 10. Secuencia de trabajo para el siguiente ciclo

1. Abrir PR-0 y lograr instalación + migración + baseline de pruebas reproducible.
2. Congelar el contrato de `/territory` y acordarlo con Front (PR-1).
3. Acordar actividad/alias y revisar reglas con casos golden (PR-2).
4. Conectar el agregador y la geometría opcional (PR-3).
5. Validar/cargar trámites reales del caso piloto (PR-4).
6. Ejecutar matriz y liberar v0.3.0 solo cuando no queden fallos P0/P1 (PR-5).

**Regla de gestión:** no iniciar IA ni ampliar catálogo de trámites hasta que este vertical slice funcione de forma determinista, trazable y repetible.
