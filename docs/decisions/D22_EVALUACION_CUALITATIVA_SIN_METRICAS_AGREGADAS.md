# D22 — Evaluación cualitativa sin métricas agregadas de conformidad

**Fecha:** 2026-11-18  
**Estado:** ADOPTADA en D21 y APROBADA METODOLÓGICAMENTE para el futuro P0/E1–E3 por decisión expresa del investigador (2026-11-18). Migración del ejecutor y preparación técnica del Pilot pendientes.  
**Antecedente:** [D20](D20_PRIORIZACION_AUDITORIA_CUALITATIVA_CONFORMIDAD.md).  
**Coordinación y evidencia:** [D21](D21_AGENT_LED_COORDINATION_PASSIVE_EVIDENCE.md).  
**Método y diagrama:** [Modelo metodológico](../../evaluation/methodology/MODELO_EVALUACION_OBSERVACIONAL_CORE_V1.md).  
**Reglas de obligación:** Core-V1 v8 (conservadas sin alterar).

## Problema metodológico

Los eventos nativos de Codex, las declaraciones de los agentes y los objetos derivados por Python no tienen idéntica fuerza probatoria. Agregar obligaciones satisfechas en una cifra puede ocultar que otros atributos carecen de evidencia suficiente. El estudio adopta una auditoría cualitativa integral, sin puntajes agregados de conformidad.

## Decisión

1. **Resultado de conformidad:** matriz cualitativa de cada obligación v8 de las dimensiones Stage, Handoff, Artifact, Gate e IOContract. Cada juicio consigna aplicabilidad, atributos exigidos, evidencia con referencias exactas, procedencia, cronología, contraevidencia, justificación y revisor.
2. **Estados preservados:** SATISFIED, VIOLATED, NOT_OBSERVABLE y NOT_APPLICABLE, sin estados adicionales ni clasificación favorable por defecto.
3. **Sin métricas agregadas:** no calcular ni reportar los vectores C_d/E_d, promedios, porcentajes, puntuaciones ni conteos agregados como sustitutos del juicio por obligación. La falta de observabilidad se documenta por ID y causa.
4. **Transformación PIM→PSM:** auditoría cualitativa independiente sobre la correspondencia concepto→mecanismo, atributos, restricciones, equivalencia semántica y diferencias de serialización. Inferir una intención comunicacional no demuestra por sí mismo que se haya creado el envelope estructurado del PSM congelado.
5. **ConformanceAnalyzer:** puede conservarse intacto como herramienta técnica de diagnóstico, con comparación opcional de estados por obligación. Sus métricas heredadas no se incorporan al resultado oficial del estudio en esta ruta.
6. **AccessPolicy y CV01–CV06:** informar hallazgos y violaciones críticas individualmente, sin compensación numérica.
7. **FunctionalAdequacy:** resultado independiente del evaluador FeatureBench, aplicado al ChangeSet final identificable y reconstruible. Los valores originales F2P/P2P del oracle se documentan como resultado funcional, no de conformidad.
8. **Auditoría posterior:** no programar desde Python roles, Handoffs, correcciones ni decisiones de HumanActor para producir conformidad. Preservar trazas y decisiones originales.
9. **Reproducibilidad:** fijar la rúbrica, versión del método, casos, evaluador e instrucciones antes de E1–E3. Registrar conflictos entre revisores y limitaciones de independencia.

## Relación con decisiones anteriores

D20 priorizaba el juicio cualitativo pero permitía cifras agregadas como indicadores secundarios. **D22 reemplaza expresamente ese aspecto en la ruta D21**, manteniendo la clasificación y el análisis de procedencia propuestos por D20.

Las obligaciones v8 continúan vigentes como **inventario de criterios**, reglas de aplicabilidad, AccessPolicy y violaciones críticas. Sus fórmulas C_d/E_d son disposiciones históricas **no aplicadas** al nuevo método de evaluación. Los nombres heredados C_stage, etc., designan dimensiones conceptuales y no variables que deban calcularse.

La [enmienda formal pre-Pilot](../../evaluation/methodology/ENMIENDA_PREPILOT_METODO_CUALITATIVO_D22.md) fue **aprobada explícitamente el 2026-11-18** para sustituir los criterios metodológicos incompatibles en el futuro P0 observacional y E1–E3. El runner histórico, sus runbooks y la validación C1–C9 aún contienen métricas y coordinación de la variante anterior: su código no queda migrado por esta decisión documental. Se exige actualizar el instrumento, los criterios técnicos de salida y los reportes antes del P0, con baseline y versión fijados. No adaptar los criterios después de observar los resultados formales.

## Productos exigidos

- Matriz de correspondencia estática PIM→PSM.
- Matriz cualitativa de obligaciones del proceso, con fuentes y contraevidencias.
- Hallazgos individuales de AccessPolicy y CV01–CV06.
- Dictamen sobre suficiencia observacional por obligación, sin agregaciones.
- Resultado funcional independiente de FeatureBench sobre candidata final exacta.

**Límite:** un run de desarrollo o una prueba sintética no constituye un resultado formal de P0/E1–E3.
