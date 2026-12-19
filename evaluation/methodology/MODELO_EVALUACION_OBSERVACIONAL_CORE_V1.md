# Modelo metodológico de evaluación observacional — Core-V1

**Versión:** 1.0 / 2026-11-18  
**Naturaleza:** documento **metodológico**, no una modificación del modelo PIM ni un nuevo diseño arquitectónico.  
**Método:** [D22](../../docs/decisions/D22_EVALUACION_CUALITATIVA_SIN_METRICAS_AGREGADAS.md) y [protocolo cualitativo](PROTOCOLO_AUDITORIA_CUALITATIVA_CORE_V1.md).  
**Base de criterios:** PIM v5, transformación PSM v2 y obligaciones de conformidad v8.

## Diagrama del proceso de obtención y evaluación de evidencia

Este es el **único diagrama** del documento. Las líneas de telemetría indican observación pasiva; las instrucciones declarativas guían al Orchestrator, sin que Python determine por adelantado qué rol actúa después.

~~~mermaid
flowchart TD
    A["FeatureBench / caso experimental<br/>problem_statement + código base preparado"] --> B["Orchestrator Codex"]

    C["AGENTS.md<br/>RoleProfiles<br/>Skills<br/>IOContracts"] -. guía .-> B

    B <-->|"delegaciones, solicitudes, resultados"| D["Especialistas Codex"]
    B <-->|"solicitudes y decisiones de Gate"| E["HumanActor"]

    B -. telemetría nativa .-> F["Codex App Server / JSON-RPC"]
    D -. telemetría nativa .-> F

    F --> G["Trazas crudas<br/>threads, turns, items, tool calls, mensajes"]
    E --> H["Registro verificable de decisiones humanas"]

    D --> I["Artifacts y cambios físicos<br/>Specification, TaskList, TechnicalPlan,<br/>SystemMap, ChangeSet, TestSuite,<br/>ExecutionTrace, SecurityReport"]

    G --> J["Auditoría cualitativa de conformidad"]
    H --> J
    I --> J
    C --> J

    J --> J1["Evaluación PIM → PSM"]
    J --> J2["Evaluación del proceso ejecutado"]

    J1 --> K["Resultado cualitativo de conformidad arquitectónica"]
    J2 --> K

    I --> L["Parche / ChangeSet final"]
    L --> M["Evaluador externo FeatureBench"]
    M --> N["Resultado de adecuación funcional"]
~~~

## Qué se evalúa, de dónde procede y qué produce

| Objeto evaluado | Evidencia original | Cómo se examina | Producto |
|---|---|---|---|
| Correspondencia PIM→PSM | PIM v5, mapeo v2, AGENTS.md, RoleProfiles, Skills, contratos y config Codex | Matriz concepto→mecanismo; equivalencia semántica versus formato serializado; límites conocidos | Dictamen de correspondencia arquitectónica |
| Stage | Threads, turnos, cronología, publicaciones y decisiones de Gate | Obligaciones ST01–ST10 según condiciones de activación | Juicios cualitativos Stage |
| Handoff | Mensajes nativos, spawnAgent, recepción/espera, identidades y respuestas | CH01–CH09 y CHI01–CHI14, atributo por atributo; distinguir declaración de inferencia | Juicios cualitativos Handoff |
| Artifact | Archivos físicos, publicaciones, hashes, diffs, revisiones y autoría observada | CA01–CA15; distinguir edición y publicación | Juicios cualitativos Artifact |
| Gate | Solicitudes del Orchestrator, actor humano y decisión registrada con artefactos revisados | CG01–CG09; la aprobación nativa de Codex no equivale a aprobación humana del proceso | Juicios cualitativos Gate |
| IOContract | TOML, RoleProfiles, mensajes y uso/publicación observados | CC01/CC02 por frontera de tipo declarada | Juicios cualitativos IOContract |
| AccessPolicy y críticas | Configuración de acceso, acciones READ/CREATE/WRITE, Gates y auditorías | Hallazgos separados y CV01–CV06 por condición | Dictamen independiente, sin puntajes |
| Funcionalidad | ChangeSet final reconstruible; evaluador FeatureBench externo | Pruebas reservadas FAIL_TO_PASS y PASS_TO_PASS sin filtración al agente | Resultado de adecuación funcional |

**Proveniencia:** las trazas de App Server y archivos físicos son fuentes primarias. Los índices y eventos normalizados son derivados que apuntan a evidencia original; no acreditan atributos semánticos que el agente nunca declaró. Las decisiones de HumanActor requieren registro atribuible e independiente. Un archivo modificado no equivale automáticamente a Artifact publicado.

## Procedimiento por ejecución

1. Fijar identidad de run, versión del framework, instancia y baseline preparado, SHA y digest del problem_statement permitido. La entrada inicial HumanActor→Orchestrator no es Handoff ni Gate.
2. Ejecutar el trabajo mediante Orchestrator y especialistas nativos; el Orchestrator sigue instrucciones y los Gates los decide realmente HumanActor.
3. Conservar flujos JSON-RPC, historiales de threads/turnos/items, resultados, artefactos, revisiones, decisiones humanas y estado de completitud de captura.
4. Generar el índice técnico posterior mediante scripts/index_native_agent_traces.py, conservando evidencia_ref y SHA del raw original. No reconstruir automáticamente Handoffs.
5. Auditar la correspondencia estática PIM→PSM por concepto y registrar discrepancias semánticas o de serialización.
6. Auditar cronología e interacciones del proceso con todas las obligaciones v8, estados normativos, procedencia por atributo, contraevidencia y revisor.
7. Registrar por separado AccessPolicy, CV01–CV06 y propiedades no observables.
8. Reconstruir la candidata final exacta y ejecutar FeatureBench como oracle externo; preservar F2P/P2P, sin exponer datos ocultos a agentes.
9. Presentar matrices cualitativas y resultado funcional por caso, amenazas a la validez y trazabilidad entre fuentes y juicios.

## Regla de presentación

No se calculan ni presentan métricas agregadas de conformidad, vectores C_d/E_d, porcentajes ni puntajes. La **matriz por obligación** es el resultado principal. FeatureBench conserva su propio resultado de pruebas para la adecuación funcional.

**Estado:** método adoptado para la ruta observacional experimental. Su sustitución de los criterios históricos formales de P0/E1–E3 requiere enmienda y congelación anteriores a los casos.
