# TADiA — Documento de producto

Sistema de Gestión Inteligente · InnovaLab 2C 2026 · Equipo 7 · Nov 19, 2026 · @Wanu

## Resumen ejecutivo

**TADiA te dice, antes de invertir, si tu comercio puede funcionar en esa dirección, y después te acompaña a armar el trámite de habilitación con una IA que revisa cada dato y cada documento.**

Hoy, para abrir un comercio en CABA, una persona tiene que cruzar por su cuenta Ciudad 3D, el Código Urbanístico, las fichas de trámite, TAD, miBA, AGIP y ARCA. TADiA une ese recorrido en un solo lugar y en tres momentos:

1. **Diagnóstico por parcela.** Dirección + rubro → si es viable, con qué condiciones, por qué vía se tramita y qué norma lo respalda.
2. **Guía con IA y fuentes citadas.** Preguntas en lenguaje natural, respondidas solo con normativa oficial y con la cita de cada dato. Si no hay respaldo, la IA lo dice.
3. **Tramitación asistida.** Una simulación realista del trámite (datos, archivos, declaraciones), donde la IA verifica la carga antes de presentarla.

**Pitch en una frase:** *BAX te ayuda a hacer trámites. TADiA te dice si tu negocio puede funcionar ahí, por qué, y te deja el trámite listo para presentar.*

**Caso piloto:** una cafetería para llevar (rubro 1.5.3), que puede tramitarse por la habilitación exprés en TAD.

## El problema

**Abrir un comercio en CABA exige pasar por al menos 6 plataformas y 7 o más normas, sin que ninguna diga si ese rubro entra en esa dirección y qué hacer después.**

Solo para la cafetería para llevar del caso piloto, el recorrido completo tiene 18 pasos en tres etapas: antes, durante y después del trámite.

- **La información está fragmentada.** La zonificación está en Ciudad 3D. Los usos permitidos, en el Cuadro 3.3 del Código Urbanístico. Las condiciones de la vía exprés, en la Res. 96/AGC/25. Los requisitos, en fichas de trámite. El trámite, en TAD. El alta impositiva, en ARCA y AGIP.
- **El lenguaje es técnico.** Hay que entender "mixturas de uso", "DDRR", "Certificado de Aptitud Ambiental" o "Grupo 1 del Sistema de Autoprotección".
- **El error se descubre tarde.** Un dato mal cargado, un local con entrepiso o uno en una galería deriva el trámite a otra vía, y eso trae observaciones (30 días para responder), reprocesos y meses de alquiler pagados sin poder abrir.
- **Las herramientas oficiales no cruzan los datos.** Cada una resuelve una parte: BAX resuelve turnos, reclamos y documentos; Ciudad 3D muestra la parcela; TAD recibe el trámite. Ninguna responde la pregunta completa: *¿puedo abrir esto acá, y cómo?*

**Consecuencia:** la persona emprendedora firma un alquiler antes de saber si puede habilitar, o paga un gestor para responder algo que los datos públicos ya permiten responder.

## Público objetivo

**El usuario principal es quien emprende su primer comercio pequeño. El segundo segmento son los profesionales que habilitan locales para terceros.**

| Segmento | Quién es | Qué necesita | Cómo lo usa |
| --- | --- | --- | --- |
| **Primario: emprendedor primerizo** | Persona que abre su primer local (cafetería, kiosco, local de ropa) de hasta 200 m² | Saber si puede, cuánto tarda y qué tiene que juntar, sin pagar un gestor | Consulta antes de alquilar, se guía paso a paso y arma el trámite |
| **Secundario: profesionales** | Gestores, arquitectos matriculados, contadores | Analizar muchas direcciones rápido y dejar evidencia para el cliente | Desde una computadora: compara parcelas y exporta el informe |
| **Secundario: sector inmobiliario y franquicias** | Inmobiliarias comerciales, marcas que se expanden | Saber qué rubros entran en un local antes de ofrecerlo | Para filtrar locales y argumentar ante el cliente |
| **Institucional: la Ciudad** | AGC, Desarrollo Económico, Secretaría de Innovación | Menos trámites mal presentados y menos consultas repetidas | Como prototipo de lo que prioriza el Decreto 97/2026 |

**Persona para la presentación:** *Lucía, 29 años, barista. Encontró un local de 40 m² en Corrientes 2500 y quiere abrir un café para llevar. Nunca hizo un trámite comercial. Antes de firmar el alquiler necesita saber si puede.* El caso Corrientes 2500, 40 m², es el mismo que usa la evaluación del backend, así que la demo es reproducible.

## La solución

**TADiA acompaña todo el recorrido en tres etapas conectadas, con un asistente que conoce el caso en cada una, y termina derivando al trámite oficial.**

&#91;embedded content: recorrido de TADiA · 3 etapas y la derivación a TAD\]

Las etapas 1 y 2 ya funcionan en el backend. La 3 es el diferencial nuevo y se detalla en la sección siguiente. TADiA no emite autorizaciones: la presentación real sigue siendo en TAD, con miBA nivel 3.

## Módulo de tramitación asistida (simulación)

**Es un "simulador de vuelo" del trámite exprés (TAD N° 2228): la persona carga datos y documentos como lo haría en TAD, y una IA los revisa antes de presentarlos, con una explicación y la norma de cada observación.**

En el MVP no hay conexión con miBA, TAD ni AGIP, así que todo funciona como un expediente simulado. Esa limitación se presenta como una ventaja: el usuario practica sin riesgo y llega al trámite real con todo listo y revisado.

### Etapas del expediente simulado

Las etapas siguen el recorrido real de 18 pasos del corpus del piloto.

| Etapa | Qué carga el usuario | Qué verifica la IA o el sistema | Resultado |
| --- | --- | --- | --- |
| **A1. Identidad** (miBA nivel 3, simulado) | Nombre, DNI, foto del DNI | Que el documento sea legible y que nombre y número coincidan con lo declarado | Identidad "validada" en el expediente |
| **A2. Titular jurídico** (si corresponde) | Contrato social, constancia de CUIT, poder | Que el representante figure en el estatuto y que el CUIT coincida | Apoderamiento simulado |
| **A3. Alta impositiva** | Constancia de Monotributo o de Ingresos Brutos (PDF) | Extrae CUIT, nombre y actividad, y controla que coincidan con el titular y que la actividad sea gastronómica | CUIT listo para el trámite |
| **A4. Derecho de ocupación** | Contrato de alquiler o escritura y, si es PH, el reglamento de copropiedad | Extrae dirección, superficie, vigencia y partes, y controla que la dirección sea la consultada y que el contrato esté vigente | Local vinculado al expediente |
| **A5. Uso en la parcela** | Nada: sale del diagnóstico | Cuadro 3.3, mixtura del área y superficie máxima | Rubro 1.5.3 permitido o no |
| **B1. Ubicación** | Confirma la dirección | Autocompleta SMP y partida desde la parcela | Igual que el paso 2 de TAD |
| **B2. Datos del local** | Superficie, plantas, entrepiso, galería, ventilación, accesibilidad | Reglas de la vía exprés: hasta 200 m², sin entrepiso, fuera de galerías y de edificios catalogados | Si no cumple, deriva a la vía que corresponde, como hace TAD |
| **B3. Rubro y declaraciones juradas** | Rubro y aceptación de cada declaración | Explica cada declaración en lenguaje claro antes de aceptarla | Declaraciones firmadas en la simulación |
| **B4. Pre-revisión por IA** | Nada | Semáforo por campo y por documento, con cruces entre documentos (nombre, CUIT, dirección, superficie) | Lista de correcciones o "listo para presentar" |
| **B5. Presentación** | Confirma | — | Certificado de Aptitud Ambiental, Certificado de Autorización y oblea QR, todo con marca "SIMULACIÓN" |
| **C. Después de la autorización** | Avances del checklist | Recordatorios y guía | Oblea exhibida, Libro Digital, inspección posterior, carnet de manipulador de alimentos, declaración jurada de autoprotección (Grupo 1) |

### Cómo verifica la IA

- **Reglas deterministas para decidir, IA para leer y explicar.** Los límites (200 m², entrepiso, mixtura) los decide el backend con reglas. La IA extrae datos de los documentos y explica en lenguaje claro. Así, la decisión no depende de una alucinación.
- **Extracción de documentos.** Un modelo multimodal (Gemini, que ya usa el proyecto) devuelve JSON estructurado: tipo de documento, nombre, CUIT, dirección, fechas y superficie.
- **Cruces entre documentos.** El mismo titular, CUIT y dirección en todos los documentos. Es la causa de observación más fácil de prevenir.
- **Cada observación con su cita.** Por ejemplo: "El local tiene entrepiso; la vía exprés no lo admite (Res. 96/AGC/25, Anexo I, art. 23 a)".
- **Asistente siempre disponible.** En cada pantalla, el chat con RAG conoce la etapa y los datos ya cargados.

### Alcance del MVP y resguardos

- Un solo recorrido completo: cafetería para llevar por la vía exprés. Los demás casos muestran la derivación y la guía, sin simular el trámite.
- **Kit de documentos de muestra** descargable (DNI, constancia y contrato ficticios, uno de ellos con un error a propósito) para la demo y las pruebas.
- Marca "SIMULACIÓN — sin validez oficial" en cada certificado. Los documentos reales se borran al cerrar el expediente, siguiendo la minimización de datos que ya aplica el backend.
- Al final: **carpeta lista para TAD**, un PDF con los datos revisados, el checklist y el enlace directo al trámite real.

## Características destacadas

**Lo que vuelve a TADiA único es que cruza datos territoriales, normativos y del trámite a nivel de parcela, y que cada afirmación de la IA tiene su fuente.**

| Característica | Qué hace | Respaldo hoy |
| --- | --- | --- |
| **Consulta en lenguaje natural** | "Quiero abrir un café para llevar en Corrientes 2500" → rubro + dirección, con confirmación si es ambiguo | Catálogo de alias + intérprete con Gemini |
| **Diagnóstico por parcela** | Viabilidad del rubro en la parcela exacta: mixtura, superficie máxima, distritos especiales | 318.046 parcelas, 325 actividades, 1.300 reglas de uso |
| **Mapa con el polígono real** | Dibuja la parcela y su contexto, no un punto aproximado | Polígonos cargados para todas las parcelas (falta conectarlo en el frontend) |
| **Vía de trámite y condiciones** | Dice si corresponde la vía exprés o con plano, y por qué | Res. 96/AGC/25, Anexo II |
| **Asistente con citas validadas** | Responde solo desde 26 fuentes oficiales y muestra la cita de cada dato | RAG: 100 % de respuestas con cita válida y 0 % de falsos "sin evidencia" en 41 preguntas de prueba |
| **Honestidad** | Ante algo fuera de alcance responde "no tengo respaldo" en vez de inventar | 100 % de las preguntas fuera de alcance rechazadas en la evaluación |
| **Tramitación asistida** | Expediente simulado con revisión de documentos por IA | Nuevo (sección anterior) |
| **Auditoría** | Cada consulta guarda qué evidencia se usó | Tablas `query_runs` y `query_evidence` |
| **Datos con fecha de corte** | Cada fuente muestra de cuándo es | Campo `sources` en la respuesta |

## Resultados y beneficios

**Para quien emprende, TADiA convierte semanas de averiguaciones en minutos y evita las observaciones más comunes. Para la Ciudad, significa trámites mejor presentados y menos consultas repetidas.**

**Para el emprendedor**

- **Decide antes de firmar.** Sabe si el rubro entra en el local antes de comprometer un alquiler.
- **Una sola respuesta en vez de seis plataformas.** Territorio, normativa, trámite y pasos, juntos.
- **Presenta bien la primera vez.** La pre-revisión detecta inconsistencias que en el trámite real llevan a observaciones con 30 días para responder.
- **Entiende lo que firma.** Cada declaración jurada viene explicada en lenguaje claro.
- **Confianza.** Cada dato tiene su norma. Puede verificarlo o mostrárselo a un profesional.
- **Ahorro.** En el caso simple (exprés, gratuito) no necesita gestor.

**Para profesionales**

- Análisis rápido de varias direcciones y un informe exportable para el cliente.

**Para la Ciudad**

- Menos trámites mal presentados y menos derivaciones, y más cumplimiento posterior (oblea, Libro Digital, carnets).
- Un prototipo funcional de la prioridad del Decreto 97/2026: IA aplicada a la habilitación de actividades económicas.

**Métricas para validar en pruebas con usuarios** (aún sin medir):

- tiempo hasta saber si el rubro es viable;
- porcentaje de expedientes simulados que llegan a "listo para presentar" sin ayuda;
- errores que detecta la pre-revisión por expediente;
- comprensión declarada del proceso, antes y después.

## Diferenciación frente a BAX y las herramientas de la Ciudad

**Cada herramienta oficial resuelve una parte del recorrido. TADiA es la única que lo une, de la pregunta "¿puedo?" al trámite listo para presentar.**

[BAX](https://bax.buenosaires.gob.ar/) es una app móvil con login de miBA, lanzada el 2/7/2026, con más de 110 mil usuarios según la Ciudad. Resuelve turnos, reclamos con foto, documentos digitales, seguimiento de trámites, subte, tránsito y agenda cultural. En sus fuentes públicas no aparecen mapas, consultas por parcela, habilitaciones comerciales ni citas de fuentes.

| Dimensión | BAX | Ciudad 3D | TAD / SSIT (AGC) | TADiA |
| --- | --- | --- | --- | --- |
| Pregunta que responde | "Quiero hacer un trámite, un turno o un reclamo" | "¿Qué dice el código de esta parcela?" | "Presentá tu trámite" | "¿Puedo abrir esto acá, cómo, y está bien lo que voy a presentar?" |
| Lenguaje natural | Sí (texto y voz) | No | No | Sí |
| Viabilidad del rubro en la parcela | No hay evidencia | Datos técnicos, sin interpretar | No (se descubre al presentar) | Sí, explicada |
| Vía de trámite y condiciones | No hay evidencia | No | Deriva tarde, al presentar | Sí, antes de empezar |
| Mapa | No | Sí (3D) | No | Sí, con el polígono y el diagnóstico |
| Fuentes citadas | No se ven | No aplica | No aplica | Sí, validadas |
| Revisión previa de documentos | No | No | No: el error vuelve como observación | Sí, con IA |
| Canal | App móvil + miBA | Web | Web + miBA nivel 3 | Web sin login, celular o computadora |
| Valor oficial | Sí | Sí | Sí | No (orienta y prepara) |

**Posicionamiento:** TADiA no compite con BAX ni con TAD, sino que los complementa. Prepara a la persona y la deriva al trámite oficial con todo revisado. Ante el jurado, la frase es: *"somos el paso que falta antes de TAD"*.

**Lo que no hay que construir** porque BAX ya gana ahí: turnos, reclamos, billetera de documentos, notificaciones y voz.

Pendiente: comprobar con la prueba de 8 preguntas en BAX desde el celular (ver Recomendaciones) los "no hay evidencia" de la tabla. Por ahora se basan solo en fuentes públicas.

## Auditoría del estado actual

**El backend 0.4.x ya cubre el diagnóstico y el asistente en producción. La brecha principal es que el frontend todavía no usa esas capacidades, y el módulo de tramitación está por construir.**

Fuente: `BACKEND/docs/ESTADO.md` (corte 18/11/2026) y revisión del repositorio.

| Área | Estado | Detalle | Prioridad para la demo |
| --- | --- | --- | --- |
| Diagnóstico territorial (`/territory`) | Hecho | Dirección → USIG → parcela, con reglas de uso y vía de trámite | — |
| Asistente RAG (`/assistant`) | Hecho en backend | 26 fuentes, 235 fragmentos, citas validadas, latencia p50 de 2,7 s | **Alta:** el frontend sigue usando Groq, hay que cambiarlo a `/assistant` |
| Servicio que usa el frontend | Desactualizado | Sigue en 0.3.7 (T0) | **Alta:** sin esto, la demo no muestra lo nuevo |
| Polígonos en el mapa | Hecho en backend | Falta `include_geometry: true` y dejar el rectángulo (D5) | **Alta:** es lo que más impacta en el video |
| Rubro ambiguo "cafetería" | Hecho en backend | El frontend debe mostrar la elección entre 1.5 y 1.5.3 (D1) | Media |
| Tokens expuestos en el frontend | Riesgo | Rotar `GROQ_TOKEN` y `OVERPASS_TOKEN` (T0c) | **Alta**, por seguridad |
| Trámites estructurados | Parcial | Solo el piloto; tablas de procedimientos vacías (D4) | Baja: el MVP es el piloto |
| Cobertura de otros rubros | Parcial | El corpus cubre la cafetería para llevar (D7) | Baja |
| Tramitación asistida | No existe | Hay que crear expediente, carga de archivos, extracción, reglas y certificados simulados | **Alta:** es el diferencial nuevo |
| Exportar informe o carpeta | No existe | PDF del diagnóstico y de la carpeta para TAD | Media |
| Seguridad antes de abrir al público | Pendiente | Autenticación, retención y monitoreo (T4) | Baja para la demo |

**Lectura:** lo más rentable para la presentación es (1) poner en el frontend lo que el backend ya resuelve y (2) construir una versión demostrable del expediente simulado para el caso piloto.

## Recomendaciones y oportunidades

**Para la presentación, lo prioritario es mostrar el recorrido completo del caso piloto: diagnóstico, mapa, asistente con citas y expediente simulado. Lo demás se presenta como hoja de ruta.**

### Recomendaciones del análisis de BAX

1. **Poner el informe por parcela como pantalla principal.** Viabilidad, condiciones, vía, documentación, mapa y fuentes, en una sola vista.
2. **Mostrar la confianza como una función del producto.** Norma y fecha en cada dato, y "no tengo respaldo" cuando no lo hay.
3. **Sumar a los profesionales como segundo público.** Uso en computadora, comparación de direcciones e informe exportable.
4. **Agregar capas comerciales.** Competencia gastronómica cercana y permisos de mesas en la vereda: los datasets ya están identificados en DATA/sem1.
5. **Complementar, no competir.** Terminar el recorrido con la derivación a TAD y la carpeta lista. No construir turnos, reclamos, documentos ni voz.
6. **Hacer la prueba en BAX.** Las 8 preguntas desde el celular, con capturas, para que la comparativa use evidencia propia.

### Nuevas oportunidades

| Oportunidad | Por qué suma | Esfuerzo | Cuándo |
| --- | --- | --- | --- |
| **Simulador "¿y si…?"** | Cambiar la superficie a 250 m² o agregar mesas y ver en vivo cómo cambia la vía (exprés → con plano, 1.5.3 → 1.5). Es muy visual para el video | Bajo: las reglas ya existen | Demo |
| **Pre-revisión de documentos con un error a propósito** | La escena más fuerte de la demo: la IA detecta que el contrato tiene otra dirección | Medio | Demo |
| **Tarjeta de viabilidad para compartir** | Un resumen visual (semáforo, rubro, dirección, vía) que se manda por WhatsApp al socio o al dueño del local. Hace crecer el uso de boca en boca | Bajo | Demo |
| **Comparador de locales** | Dos o tres direcciones lado a lado para el mismo rubro | Medio | Después |
| **Calendario de obligaciones** | Después de la habilitación: inspección, vigencia del carnet de manipulador, declaración de autoprotección | Bajo | Después |
| **Expediente compartido con el contador o gestor** | Un enlace de solo lectura para que un profesional revise | Medio | Después |
| **Tablero para la Ciudad** | Datos anónimos: qué rubros se consultan, dónde, y qué condición bloquea más trámites. Le da a la Ciudad información para sus políticas | Medio | Hoja de ruta |
| **TADiA como agente para el Hub de IA** | Exponer el diagnóstico como API para que BAX u otro canal oficial lo use. Convierte la competencia en una integración | Medio | Hoja de ruta |
| **Más rubros** | El proceso de ingesta del corpus se repite para otros rubros (kiosco, indumentaria, peluquería) | Alto por rubro | Hoja de ruta |
| **Modo lectura fácil** | Explicaciones en lenguaje simple para personas sin formación técnica | Bajo | Después |

## Riesgos y mitigaciones

**El mayor riesgo es que la Ciudad cubra este caso con sus propias herramientas. La respuesta es presentarse como prototipo e integración, no como competencia.**

| Riesgo | Mitigación |
| --- | --- |
| El [Decreto 97/2026](https://documentosboletinoficial.buenosaires.gob.ar/publico/ck_PE-DEC-AJG-AJG-97-26-7320.pdf) prioriza la IA en habilitaciones, así que la Ciudad puede construir lo mismo | Posicionarse como prototipo validado y como agente integrable al Hub de IA o a BAX |
| Que la simulación se confunda con un trámite real | Marca "SIMULACIÓN" en cada certificado, aviso al iniciar y derivación explícita a TAD |
| Que la IA apruebe un documento incorrecto | Las decisiones las toman reglas deterministas; la IA extrae y explica. Hay que mostrar lo que la IA leyó para que el usuario lo confirme |
| Datos personales en los documentos cargados | Kit de documentos ficticios para la demo, borrado al cerrar el expediente y minimización de datos |
| Normativa desactualizada | Fecha de corte visible por fuente y proceso de ingesta repetible |
| Cuota gratuita de Gemini durante la demo en vivo | Grabar la demo como respaldo, usar la cadena de modelos y respetar el tope diario |
| Cobertura de un solo rubro | Presentarlo como profundidad elegida a propósito y mostrar la hoja de ruta de rubros |

## Presentación: 6 diapositivas en 2 minutos

**Una idea por diapositiva y unos 20 segundos para cada una. La demo es el centro: si hay una sola captura, que sea la IA detectando un error en un documento.**

| # | Tiempo | Diapositiva | En pantalla | Qué decir |
| --- | --- | --- | --- | --- |
| 1 | 0:00–0:15 | **El problema** | Lucía frente a un local con cartel "Alquila" y seis logos (Ciudad 3D, Código Urbanístico, TAD, miBA, AGIP, ARCA) | "Lucía quiere abrir un café. Antes de firmar el alquiler necesita saber si puede, y la respuesta está repartida en seis plataformas." |
| 2 | 0:15–0:35 | **TADiA** | Logo + "Diagnóstico → Guía → Trámite" | "TADiA responde en un solo lugar si su negocio puede funcionar ahí y la acompaña hasta dejar el trámite listo." |
| 3 | 0:35–1:05 | **Demo** | Capturas: consulta → mapa con el polígono → "Viable por vía exprés" → respuesta con cita → la IA marca el contrato con otra dirección | "Escribe lo que quiere hacer y dónde. TADiA cruza 318 mil parcelas con la normativa, cita cada fuente y revisa sus documentos antes de presentarlos." |
| 4 | 1:05–1:25 | **Por qué es distinto** | Tabla corta: BAX / Ciudad 3D / TAD / TADiA | "BAX te ayuda a hacer trámites; Ciudad 3D muestra datos; TAD recibe el trámite. TADiA es el paso que falta antes de TAD." |
| 5 | 1:25–1:45 | **Impacto y evidencia** | Datos: 318.046 parcelas, 26 fuentes, 100 % de respuestas con cita, 0 respuestas inventadas fuera de alcance | "Para el emprendedor, menos tiempo y menos errores. Para la Ciudad, trámites mejor presentados, alineados con el Decreto 97/2026." |
| 6 | 1:45–2:00 | **Lo que sigue** | Hoja de ruta: más rubros, API para el Hub de IA, tablero para la Ciudad + cierre | "Hoy, una cafetería. Mañana, cualquier comercio de la Ciudad. TADiA: abrí tu negocio sabiendo que puede funcionar." |

**Consejos de diseño:** pocas palabras por diapositiva, capturas reales de la app (no maquetas), un color de acento para lo que hace TADiA y números grandes en la diapositiva 5.

## Guion del video publicitario (1 minuto)

**Es una historia con un personaje y un giro: el error que la IA descubre a tiempo. Tono cálido y porteño, con música que crece hacia el final.**

| Tiempo | Imagen | Voz en off o texto |
| --- | --- | --- |
| 0:00–0:06 | Lucía prepara un café. Corte a una persiana con el cartel "Alquila" | "Hace años que sueño con mi propio café." |
| 0:06–0:14 | Pestañas del navegador que se multiplican: Ciudad 3D, PDF del código, TAD, AGIP. Cara de confusión | "Pero… ¿puedo abrirlo acá? ¿Qué trámite hago? ¿Qué papeles necesito?" |
| 0:14–0:22 | Cierra todo y abre TADiA. Escribe: "Quiero abrir un café para llevar en Corrientes 2500" | "Hasta que lo pregunté así, como se lo preguntaría a alguien." |
| 0:22–0:32 | El mapa hace zoom y se ilumina el polígono de la parcela. Aparece "Viable — Habilitación exprés" con las condiciones | "En segundos: sí se puede, por qué vía, y con qué norma lo respalda." |
| 0:32–0:44 | Carga documentos en el expediente. La IA marca en ámbar: "La dirección del contrato no coincide con la del local" | "Y cuando cargué mis papeles, me avisó del error antes de presentarlo." |
| 0:44–0:52 | Todo en verde: "Listo para presentar" y la descarga de la carpeta para TAD | "Llegué al trámite oficial con todo listo." |
| 0:52–1:00 | Lucía sirve el primer café en su local. Logo de TADiA | **"TADiA. Abrí tu negocio sabiendo que puede funcionar."** |

**Producción:** grabar la pantalla de la app real con el caso Corrientes 2500 (40 m²) y el kit de documentos ficticios. Subtítulos siempre visibles, porque muchos lo verán sin sonido. Formato 16:9 para la presentación y un recorte 9:16 para redes.

## Mensajes clave, frases y datos

**Frases** (elegir una como eslogan y usarla igual en el video y en la presentación):

- "Abrí tu negocio sabiendo que puede funcionar." *(recomendado como eslogan)*
- "El paso que falta antes de TAD."
- "BAX te ayuda a hacer trámites. TADiA te dice si tu negocio puede funcionar ahí."
- "Seis plataformas, una respuesta."
- "Una IA que cita sus fuentes y te avisa cuando no sabe."
- "Practicá el trámite antes de hacerlo."

**Datos verificados para mostrar** (backend en producción, corte 18 y 19/11/2026):

| Dato | Valor |
| --- | --- |
| Parcelas analizables con su polígono | 318.046 |
| Actividades catalogadas / reglas de uso | 325 / 1.300 |
| Fuentes integradas (corpus + territoriales) | 26 |
| Fragmentos normativos indexados | 235 |
| Respuestas en alcance con cita válida | 100 % (33/33) |
| Preguntas fuera de alcance rechazadas sin inventar | 100 % (8/8) |
| Tiempo de respuesta del asistente (p50 / p95) | 2,7 s / 5,9 s |
| Pasos del recorrido completo del piloto | 18, en 3 etapas |

**Mensajes a evitar:**

- "Reemplazamos al Gobierno" o "habilitamos tu comercio": TADiA orienta y prepara, pero no emite autorizaciones.
- Comparaciones con BAX que no estén verificadas por la prueba propia.

## Fuentes

- [BAX, sitio oficial](https://bax.buenosaires.gob.ar/)
- [GCBA: Llegó BAX](https://buenosaires.gob.ar/noticias/llego-bax-la-inteligencia-artificial-de-la-ciudad-para-que-los-portenos-puedan-hacer)
- [GCBA: BAX superó las 110 mil descargas](https://buenosaires.gob.ar/noticias/bax-la-aplicacion-de-inteligencia-artificial-de-la-ciudad-ya-supero-las-110-mil-descargas)
- [La Nación: La Ciudad lanzó BAX](https://www.lanacion.com.ar/sociedad/la-ciudad-lanzo-bax-una-app-con-inteligencia-artificial-para-hacer-tramites-sacar-turnos-y-realizar-nid03072026/)
- [Decreto 97/2026, Boletín Oficial CABA](https://documentosboletinoficial.buenosaires.gob.ar/publico/ck_PE-DEC-AJG-AJG-97-26-7320.pdf)
- [GCBA: Habilitación de actividad económica](https://buenosaires.gob.ar/tramites/habilitacion-de-actividad-economica)
- [Ciudad 3D](https://ciudad3d.buenosaires.gob.ar/)
- Repositorio del proyecto: `BACKEND/docs/ESTADO.md`, `DATA/corpus/corpus_unificado_cafeteria_para_llevar.md`, `DATA/sem1-analisis-de-fuentes.md`
