# Enmienda pre-Pilot aprobada — adopción de D21/D22 para P0 y E1–E3

**Fecha:** 2026-11-18  
**Estado:** APROBADA METODOLÓGICAMENTE por decisión expresa del investigador el 2026-11-18; IMPLEMENTACIÓN TÉCNICA PENDIENTE. No se ha ejecutado P0 ni se ha migrado el ejecutor histórico.  
**Decisión adoptada en la ruta observacional:** [D22](../../docs/decisions/D22_EVALUACION_CUALITATIVA_SIN_METRICAS_AGREGADAS.md).  
**Fuente de criterios histórica:** seleccion_metodologica_y_baseline_core_v1.md, obligaciones v8 y validación C1–C9.

## Acto de aprobación y alcance

El investigador del proyecto aprobó expresamente el 2026-11-18 la
**adopción formal de D21/D22 como protocolo metodológico para el P0 observacional
y los experimentos E1–E3**. Este registro documenta la decisión metodológica;
no constituye una firma criptográfica, un evento de Gate S01/S02/S07/S08,
una decisión de HumanActor sobre Artifacts ni una certificación de
instrumentación ya implementada.

Se aprueban las sustituciones metodológicas descritas en la matriz siguiente:
la coordinación dirigida por el Orchestrator nativo; la auditoría cualitativa
individual de obligaciones v8; la conservación de VIOLATED y NOT_OBSERVABLE
con su evidencia; la prohibición de fabricar conformidad mediante el harness;
y la separación de ProcessConformance y FunctionalAdequacy mediante FeatureBench.

**Frontera de aplicación:** este documento es la decisión normativa para el
**futuro P0 observacional**. El runner/validador heredado, su runbook y sus
métricas C_d/E_d todavía existen en código y **no implementan automáticamente**
la enmienda. Hasta su adaptación y preflight, está prohibido presentar una
ejecución histórica como P0 observacional conforme a este protocolo.
Los runs anteriores conservan su método y evidencia originales.

Los instrumentos y el SHA exacto se identificarán antes del primer P0;
el baseline experimental se congelará para E1–E3 según la decisión de
salida del piloto. No se modificarán los criterios después de observar los
resultados formales.

## Justificación de la enmienda

La especificación congelada v8 y el plan histórico de P0 exigen calcular métricas C_d y E_d y utilizar eventos/envelopes normalizados como entradas del evaluador. La rama D21 evita la coordinación prescriptiva desde Python, preserva comunicaciones nativas y propone juicio cualitativo integral. Estos dos métodos no pueden tratarse como intercambiables sin cambiar explícitamente los criterios de aceptación.

## Cambios metodológicos aprobados para el P0 observacional

| Criterio P0 histórico | Decisión aprobada para D21/D22 | Evidencia de aceptación |
|---|---|---|
| 1. App Server produce traza persistible y ordenable | Conservar. Exigir completitud/incompletitud explícita y referencias raw | JSON-RPC, estado de captura, digest, metadatos de entorno |
| 2. Threads asociados mediante registro | Conservar, añadiendo corroboración de identidad y trayectoria root→children | Thread bindings y/o historial nativo completo |
| 3. Handoff/Artifact/Gate validan schemas | Sustituir la presunción de envelopes producidos por Python por auditoría semántica **y** de fidelidad PSM explícitamente separadas. No inventar un Handoff ni un Gate a partir de su ausencia | Matriz PIM→PSM y comunicación original por atributo |
| 4. Normalizer produce todos los FrameworkEvents | Conservar normalización sólo cuando tenga evidencia y procedencia; ausencia de un campo no equivale a conformidad | Cadena evento→evidence_ref y ausencia registrada |
| 5. ConformanceAnalyzer clasifica toda obligación | Sustituir dictamen automático por auditoría cualitativa estructurada para cada obligación v8 | Matriz revisada y trazable |
| 6. Cero NOT_OBSERVABLE por deficiencia instrumental | Mantener como objetivo de instrumentación, pero distinguir imposibilidad semántica de límite técnico de captura; todo caso debe justificar individualmente su alcance | Inventario de límites con acciones de corrección y decisión sobre suficiencia |
| 7. Se calculan C_d, E_d y violaciones críticas | **Eliminar cálculo y reporte de vectores, scores, porcentajes y promedios.** Mantener CV01–CV06 y AccessPolicy cualitativamente | Informes y plantilla sin cifras agregadas de conformidad |
| 8. ChangeSet reconstruible desde baseSHA | Conservar y comprobar rigurosamente para el patch final exacto | BaseSHA, diff/patch y digest |
| 9. Evaluador FeatureBench produce resultado válido | Conservar separado de la conformidad | Resultado original del oracle, F2P/P2P y vínculo a candidata final |

### Controles adicionales necesarios

- Probar delegación nativa Orchestrator→Decomposer y recepción terminal del especialista sin script Python que seleccione rol.
- Confirmar la integridad, contenido y recuperación de mensajes originales, threads, turnos e items tras el cierre de App Server.
- Implementar solicitud, interrupción y continuación de Gates S01, S02 y S07/S08 con HumanActor real y versiones revisadas, sin confundir aprobación de sandbox.
- Verificar que las características de serialización exigidas por el PSM congelado se informen aunque no se produzca un envelope literal.
- Auditar por separado la correspondencia PIM→PSM, las obligaciones del comportamiento y la funcionalidad FeatureBench.
- Actualizar los runbooks formales, formatos de reporte, verificadores de salida C1–C9 y planes de archivado para mantener trazas primarias y matrices cualitativas.
- Preservar aislamiento del gold patch y pruebas ocultas; validar que el caso FeatureBench inicia en el baseline preparado/enmascarado.
- Definir revisores, protocolo 0.2, tratamiento de desacuerdos, alcance de P0, instancias E1–E3 y SHA de baseline **antes** de evaluar los casos formales.

## Promoción controlada

1. **Decisión metodológica aprobada (2026-11-18)**: conservar este registro como autoridad de la sustitución metodológica.
2. Completar implementación y pruebas reales del camino observacional con Gates y decisiones humanas atribuibles.
3. Actualizar el runbook P0 observacional, scripts de salida, reportes y mecanismos de archivado **sin forzar conformidad**. El runbook histórico permanece como antecedente, no como ejecutor aprobado del nuevo Pilot.
4. Antes de P0, fijar y registrar el commit, configuración Codex, contratos, obligaciones v8, versión de método, instancia, herramientas y evaluador. Verificar captura e integridad de evidencia nativa.
5. Ejecutar P0 como piloto técnico de observabilidad; sus resultados no autorizan cambios dirigidos a aumentar el éxito de E1–E3.
6. Tras la decisión de suficiencia del piloto, congelar el baseline exacto y evaluar E1–E3 sin modificarlo por conveniencia.

**La aprobación de esta enmienda no constituye la ejecución, habilitación técnica ni aprobación de salida de P0.** Los runs y resultados del runner histórico no se reinterpretan ni reescriben.
