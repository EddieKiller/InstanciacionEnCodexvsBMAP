# Protocolo de auditoría cualitativa de conformidad — Core-V1

**Versión:** 0.2 / 2026-11-18  
**Ámbito:** ruta observacional D21/D22, aprobada metodológicamente para el futuro P0/E1–E3 el 2026-11-18. Obligaciones v8 como criterios cualitativos; aplicación técnica al Pilot pendiente.  
**Decisiones:** [D20](../../docs/decisions/D20_PRIORIZACION_AUDITORIA_CUALITATIVA_CONFORMIDAD.md) (antecedente) y [D22](../../docs/decisions/D22_EVALUACION_CUALITATIVA_SIN_METRICAS_AGREGADAS.md) (vigente en esta ruta).  
**Plantilla:** [matriz reutilizable](PLANTILLA_MATRIZ_CUALITATIVA_CORE_V1.md).

## 1. Propósito

Examinar sistemáticamente si una ejecución materializa las responsabilidades, etapas, interacciones, artefactos, decisiones humanas y contratos de Core-V1. El resultado principal es un juicio **por obligación** con cadena de evidencia y limitaciones explícitas. No se calculan métricas agregadas en esta ruta; la sustitución metodológica fue aprobada mediante la enmienda D21/D22, mientras que su implementación en el ejecutor formal permanece pendiente.

## 2. Unidades y fuentes

- **Unidad de análisis:** un `run_id` identificado por repositorio, `base_sha`, versión de framework, configuración efectiva, prompt/tarea y temporalidad. No mezclar runs o versiones.
- **Unidad de juicio:** cada obligación v8 activada y cada violación crítica CV01–CV06, más las observaciones de AccessPolicy en su propio apartado.
- **Fuentes primarias:** `raw-appserver-events.jsonl`, respuestas RPC con `evidence_ref`, historiales de threads/turns/items, actuaciones de herramientas, outputs de agentes y decisiones reales de HumanActor.
- **Fuentes operacionales:** `artifacts.jsonl`, `framework-events.jsonl`, archivos y digests, `observational-execution-status.json`, manifiesto y contratos.
- **Fuentes auxiliares:** `d5_audit.py`/matrices de procedencia, `ConformanceAnalyzer`, pruebas deterministas y reportes. No son evidencia independiente cuando reproducen la misma fuente.
- **Evidencia de adecuación funcional:** evaluador FeatureBench, separada del juicio de conformidad del proceso.

## 3. Procedencia y fuerza probatoria

Registrar **qué atributo concreto** demuestra cada fuente:

| Categoría de procedencia | Significado | Precaución |
|---|---|---|
| `RUNTIME_OBSERVED` | Evento de transporte/ejecución nativa, p. ej. `spawnAgent`, `wait`, `fileChange` | Prueba la acción física, no todos los atributos lógicos |
| `AGENT_DECLARED` | Contenido o decisión inequívoca atribuible a un agente, en un output o invocación | Verificar identidad, contenido, momento y consistencia |
| `DETERMINISTIC_SERIALIZATION` | Conversión validable y reproducible de una declaración/fuente a objeto PSM | No introduce decisiones semánticas nuevas |
| `POSTHOC_INFERRED` | Interpretación o enriquecimiento posterior que añade semántica no demostrada directamente | No basta por sí sola para `SATISFIED` en esos atributos |
| `UNSUPPORTED` | No existe respaldo verificable del atributo | Registrar alcance de búsqueda y límites |

Las etiquetas no son nuevos estados de conformidad ni un ranking global. Una misma obligación puede apoyarse en varias fuentes; una misma fuente puede probar un atributo y no otro.

**Reglas importantes:** el archivo creado después del turno no demuestra que se publicó durante él; `TURN_COMPLETED`/`CAPTURE_FINALIZED` no equivalen a `RUN_COMPLETED`; una solicitud `PENDING` no demuestra `APPROVED`; una herramienta nativa no es automáticamente un Handoff formal completo.

## 4. Procedimiento reproducible

### 4.1. Congelar el material evaluado

Registrar `run_id`, framework HEAD **y estado sucio/digests de cambios locales si aplica**, Codex CLI, modelo, `reasoning_effort`, configuration digest, repositorio objetivo y SHA, artefactos observados y hash de la evidencia. Distinguir evidencia histórica original de evaluaciones posteriores; nunca reescribir el run.

### 4.2. Reconstruir cronología

Ordenar RPC/turns por identidad temporal y orden de captura. Identificar root y child threads, `spawnAgent`, `wait`, resultados, publicaciones y Gates. Conservar simultáneamente:

- `t_agent`: momento observado de la actuación/declaración;
- `t_persist`: momento en que Python serializó el objeto;
- `t_audit`: momento de la evaluación.

Si no se conoce un momento exacto, declararlo desconocido. No usar `t_persist` como sustituto de `t_agent`.

### 4.3. Seleccionar obligaciones aplicables

Revisar íntegramente la v8, sin escoger sólo las obligaciones que el run parece cumplir. Documentar por qué se activa cada condición. En un run detenido intencionalmente en S01, las obligaciones de fases posteriores suelen ser condicionales/no aplicables; comprobar la condición, no asumirla.

### 4.4. Formular un juicio por obligación

Usar **únicamente** los estados normativos:

- `SATISFIED`: todos los atributos exigidos por la obligación aplicable están respaldados por evidencia suficiente.
- `VIOLATED`: se demuestra una desviación concreta o ausencia concluyente de una actuación obligatoria bajo observabilidad suficiente, con regla de ausencia explicada.
- `NOT_OBSERVABLE`: la obligación es aplicable pero no existe evidencia suficiente para decidir sin especular; distinguir ausencia de datos y datos ambiguos.
- `NOT_APPLICABLE`: no se ha activado la condición de aplicabilidad; registrar motivo.

Las observaciones parciales se consignan en la justificación; no se inventa un quinto estado `PARTIAL`. Una conformidad estructural del envelope no demuestra necesariamente legitimidad del origen ni cumplimiento temporal.

### 4.5. Buscar contraevidencia

Para cada `SATISFIED` o `VIOLATED`, contrastar con eventos que puedan desmentir el juicio: acciones directas del root, roles inconsistentes, revisiones no resolubles, ausencias de `wait`, accesos prohibidos, secuencias de Gate, source/target y código modificado. Si la captura es incompleta, registrar el límite antes de inferir ausencia.

### 4.6. Separar dimensiones y hechos

- **Stage:** orden de etapas, activaciones condicionales y ciclos.
- **Handoff:** productores/consumidores lógicos, `intent`, `purpose`, estados y correlación.
- **Artifact:** autoría, identidad, publicación/revisión, referencia, digest y disponibilidad.
- **Gate:** solicitud, referencias exactas, decisión humana y bloqueo de avance.
- **Contract:** tipos INPUT/OUTPUT y evidencia efectiva de uso/producción; presentar un input no demuestra su consumo.
- **AccessPolicy:** observaciones cualitativas aparte, sin añadir sexta dimensión cuantitativa.
- **Violaciones críticas CV01–CV06:** informar separadamente, sin compensarlas por promedios.

No mezclar `ProcessConformance` con `FunctionalAdequacy`.

### 4.7. Contraste técnico sin métricas agregadas

ConformanceAnalyzer puede utilizarse de forma opcional para depuración o contraste de **estados por obligación**, sólo si sus entradas corresponden a evidencia respaldada por fuentes originales. Sus cifras históricas C_d/E_d y cualquier puntuación agregada se excluyen de los resultados oficiales de D22. Si requiere sintetizar artificialmente un Handoff o un Gate para funcionar, no se usa en la auditoría observacional.

Registrar divergencias por ID: evidencia original, resultado automático, dictamen cualitativo, justificación y limitación. Un resultado automático no sustituye el juicio del evaluador.
### 4.8. Revisión y cierre

Identificar evaluador, fecha, fuentes y grado de independencia. Si existe segundo revisor, registrar desacuerdos y resolución con evidencia; si no, reconocer evaluación de autor único como amenaza a la validez. Aprobar la matriz sólo cuando todas las obligaciones hayan sido consideradas y cada clasificación tenga fundamento o límite explícito.

### 4.10. Principio de observación previa a la conformidad (D26)

El comportamiento de Orchestrator y de los especialistas **no se modifica durante
una ejecución para conseguir que sus registros aprueben los criterios de auditoría**.
La materialización física es un hecho técnico distinto de la conformidad formal:
un Artifact que existe pero cuyo digest declarado no coincide se registra como
persistido físicamente **y** como desviación de integridad referencial, sin
reconstruir ni rectificar el registro histórico. Del mismo modo, una delegación
nativa con envelope de Handoff no conforme se informa en ambas dimensiones,
sin asumir cumplimiento estructural ni negar el evento nativo observado.

Para cada run, proceder en el siguiente orden:

1. **Preservar** archivos originales, trazas raw, salidas de agentes,
   eventos, revisiones, manifiestos, configuración y digests; las auditorías
   y sus matrices se guardan por separado y citan el run inalterado.
2. **Describir** acciones verificables, declaraciones de los agentes, ausencia
   de actuaciones, contradicciones y límites de captura. No construir
   retrospectivamente Handoffs, Gates, tiempos o aprobaciones inexistentes.
3. **Evaluar** las obligaciones v8 aplicables con los cuatro estados D22 y
   contraevidencia específica. Las diferencias de esquema, hash, lifecycle,
   momento de publicación o AccessPolicy son resultados legítimos, aunque
   desfavorables; no se agrupan en un score.
4. **Distinguir causas**: (a) comportamiento de los agentes;
   (b) instrumentación, configuración, permisos y retención de evidencia;
   (c) seguridad o integridad del experimento. No deducir causa única de
   una desviación observable.
5. **Decidir intervenciones**: sólo los fallos que impiden producir o
   conservar evidencia fiable, ejecutar herramientas nativas o ejercer
   decisiones humanas reales justifican por sí mismos una corrección de
   infraestructura previa al Pilot. Una obligación VIOLATED por actuación
   espontánea del agente **no** obliga a reescribir sus instrucciones para
   convertirla en SATISFIED. Toda intervención se versiona antes del
   siguiente run y se mantiene la evidencia del run anterior.

La excepción de infraestructura **no** permite relajar controles de seguridad:
el aislamiento del gold patch, la autenticidad de Gates humanos, la integridad
del registro primario y la identidad reproducible de cada run siguen siendo
requisitos de validez experimental. Si faltan, se documenta y se decide la
suficiencia del Pilot antes de usar el resultado formalmente.

No confundir un smoke exploratorio donde se toleran incumplimientos
observados con el Pilot formal: su protocolo y criterios técnicos deben
quedar aprobados **antes de P0**, mediante la enmienda D21/D22; el
runbook histórico no se sustituye implícitamente. Véase
[Ruta D26 a P0 observacional](RUTA_D26_A_P0_OBSERVACIONAL.md).

### 4.9. Correspondencia estática PIM → PSM

Examinar por separado cada concepto PIM frente a su mecanismo PSM, respaldo documental, atributos verificables y limitaciones. Distinguir explícitamente la equivalencia semántica de mensajes nativos del cumplimiento literal del envelope estructurado del PSM v2. Esta matriz no se deduce de un número de Handoffs serializados.

## 5. Ejemplos de suficiencia y límites

| Evidencia | Sí demuestra | No demuestra por sí sola |
|---|---|---|
| `spawnAgent` con rol y thread atribuibles | Delegación física Orchestrator→especialista | `purpose`, todo el lifecycle del Handoff |
| Child completado + `wait` | Sincronización y recepción de resultado (si hay correlación) | Handoff `PROVIDE_RESULT` estructurado y completo |
| Marcadores Specification/TaskList del Decomposer | Autoría y contenido declarado | Publicación formal anterior al Gate |
| Python crea Handoff postejecución | Existencia de envelope persistido y campos serializados | Autoría original de `purpose` o `intent` inferidos |
| Orchestrator solicita S01 textualmente con refs | Intención de solicitar revisión, si texto/refs inequívocos | Aprobación humana ni necesariamente todos los atributos del Gate |
| `GATE_REQUESTED` sin fuente trazable | Registro persistido | Que Orchestrator solicitó efectivamente S01 |
| Ausencia de `spawnAgent` en una captura completa + modificación directa de root | Trabajo directo del root y falta de delegación en ese alcance | Una explicación causal única del comportamiento del modelo |

## 6. Producto de auditoría

Cada run debe producir una matriz del tipo [plantilla](PLANTILLA_MATRIZ_CUALITATIVA_CORE_V1.md) con: obligación, activación, exigencia, evidencias y refs, procedencia por atributo, temporalidad, contraevidencia, juicio v8, justificación, límite, evaluador y revisión.

El informe narrativo debe recoger además:
- síntesis del camino efectivamente ejecutado;
- cumplimiento demostrado y desviaciones;
- propiedades `NOT_OBSERVABLE`;
- eventos posthoc distinguidos de declaraciones;
- violaciones críticas y efecto de Gates pendientes;
- discrepancias con ConformanceAnalyzer;
- amenazas a validez (observabilidad, selección de caso, variantes de prompt, sesgo del evaluador).

**No convertir un informe incompleto en un dictamen favorable.** Identificar individualmente las obligaciones NOT_OBSERVABLE y su causa, sin producir scores, cocientes ni métricas de cobertura.

## 7. Relación con la evaluación formal

La metodología histórica de P0/E1–E3 aún exige vectores y controles técnicos incompatibles. La [enmienda D21/D22 aprobada](ENMIENDA_PREPILOT_METODO_CUALITATIVO_D22.md) sustituye esos criterios **como decisión metodológica**, no como implementación automática. Antes de P0 deben migrarse runner/validación/archivo y fijarse versiones; el baseline se congela para E1–E3 después de la decisión de suficiencia técnica del Pilot.
