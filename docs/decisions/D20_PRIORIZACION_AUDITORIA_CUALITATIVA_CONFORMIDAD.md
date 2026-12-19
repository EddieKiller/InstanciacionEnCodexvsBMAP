# D20 — Priorizar auditoría cualitativa de conformidad en Core-V1 (pre-Pilot)

> **Vigencia (2026-11-18):** la [D22](D22_EVALUACION_CUALITATIVA_SIN_METRICAS_AGREGADAS.md) sustituye prospectivamente la propuesta de utilizar métricas C_d/E_d incluso como indicadores secundarios **en la ruta observacional D21**. Las afirmaciones originales siguientes se preservan como registro histórico; no alteran automáticamente el P0 formal.

- **Fecha de decisión:** 2026-11-17.
- **Estado:** ADOPTADA para evaluación técnica exploratoria y validaciones pre-Pilot; **no sustituye todavía los criterios experimentales formales congelados**.
- **Ámbito:** D1–D5 y las futuras verificaciones técnicas de la implementación observacional de Core-V1.
- **Fuentes normativas conservadas:** `evaluation/obligations/obligaciones_conformidad_core_v1_v8.md`, PIM v5, transformación PIM→PSM v2, serialización operacional v3.
- **Protocolo operativo:** [PROTOCOLO_AUDITORIA_CUALITATIVA_CORE_V1.md](../../evaluation/methodology/PROTOCOLO_AUDITORIA_CUALITATIVA_CORE_V1.md).

## Contexto y problema

Durante D1–D5 se comprobó que las actuaciones físicas nativas, el contenido declarado por agentes y los eventos serializados posteriormente por Python no son fuentes equivalentes de prueba. En D5, por ejemplo, `spawnAgent`, `wait` y los contenidos de Specification/TaskList tienen respaldo en la traza nativa; CHI01/CHI02 fueron reconstruidos *post hoc* como objetos Handoff. S01 tiene una solicitud textual del Orchestrator, serializada posteriormente como `GATE_REQUESTED`.

El analizador existente puede informar `C_handoff = 1.0` aunque sus envelopes hayan sido reconstruidos y ciertos atributos no posean procedencia independiente. Una métrica agregada, aislada de su cobertura y origen, puede inducir a interpretar una conformidad mayor que la demostrada. La situación no justifica descartar las métricas, sino cambiar su jerarquía interpretativa durante el desarrollo.

## Decisión

1. **Resultado principal pre-Pilot:** dictamen cualitativo **estructurado por obligación v8** y soportado por referencias a evidencia, procedencia, cronología, condiciones de aplicabilidad y contraevidencia.
2. **Clasificación normativa preservada:** `SATISFIED`, `VIOLATED`, `NOT_OBSERVABLE`, `NOT_APPLICABLE`. No se introducen nuevos estados normativos.
3. **Las cinco dimensiones se conservan:** `C_stage`, `C_handoff`, `C_artifact`, `C_gate` y `C_contract`; AccessPolicy y violaciones críticas se informan por separado según v8.
4. **ConformanceAnalyzer permanece disponible:** los valores `C_d`, `E_d` y `critical_violations` se pueden conservar como indicadores descriptivos/secundarios, acompañados de sus denominadores, cobertura y limitaciones. El evaluador automático no constituye por sí solo el dictamen principal.
5. **La evaluación es pasiva:** no se utilizará el análisis para imponer comportamiento en runtime; las desviaciones deben conservarse.
6. **Sin cambios de instrumentación para adoptar esta decisión:** se reutilizan los logs, manifiestos, Artifacts, Handoffs, Gates y matrices de procedencia ya disponibles. No se requieren nuevas tools/MCP ni que agentes invoquen Python.
7. **Suficiencia por atributo/obligación:** una transformación determinista puede ser prueba válida de los atributos que realmente conserva; un envelope `POSTHOC_INFERRED` no demuestra por sí mismo `purpose`, `intent`, estados y autoría. `AGENT_DECLARED` tampoco garantiza cumplimiento automáticamente.
8. **Separación de resultados:** conformidad del proceso, suficiencia/cobertura observacional y adecuación funcional de FeatureBench se reportan por separado.

## Alcance frente al Pilot P0 y los experimentos E1–E3

**Compatibilidad documental pendiente.** `evaluation/methodology/seleccion_metodologica_y_baseline_core_v1.md` exige para P0, entre otros criterios, que el analizador clasifique las obligaciones, que no queden obligaciones aplicables no observables por deficiencias de instrumentación y que se calculen los vectores `C` y `E`. Los runbooks formales y la validación C1–C9 también utilizan el análisis automatizado.

**Esta D20 no modifica ni deroga esos criterios.** Hasta que se apruebe y versione una actualización metodológica pre-experimental, P0/E1–E3 siguen sujetos a los requisitos ya documentados. La auditoría cualitativa puede acompañarlos y detectar interpretaciones indebidas, pero no se debe declarar superado el Pilot por una auditoría narrativa ni eliminar silenciosamente sus criterios de salida.

Antes de usar la metodología predominantemente cualitativa como resultado principal de la evaluación formal de tesis, deberá decidirse y registrarse explícitamente:
- si se modifica el plan de evaluación formal;
- qué métricas e indicadores automáticos permanecen como evidencia secundaria;
- cómo se verificará la comparabilidad y confiabilidad entre casos y revisores;
- qué criterios técnicos de salida P0 requieren una enmienda;
- la fecha y versión efectivas del protocolo **antes** de observar resultados de E1–E3.

No se alterarán los casos, baseline, obligaciones, scripts ni parámetros experimentales con el objetivo de mejorar resultados observados.

## Fundamento y alternativas descartadas en esta etapa

- **Cuantitativo como único dictamen:** insuficiente ante procedencia heterogénea y cobertura parcial.
- **Eliminar ConformanceAnalyzer:** innecesario; perdería chequeos reproducibles y señales útiles.
- **Exigir publicación directa de cada objeto por cada agente:** no requerido por el PSM y costoso en tokens/herramientas; se evaluará sólo si se demuestra que una obligación no puede observarse de otro modo.
- **Permitir apreciaciones libres sin rúbrica:** rechazado por baja reproducibilidad.

## Consecuencias y límites

**Beneficios:** dictámenes explicables, transparencia sobre evidencia faltante, diagnóstico de falsos positivos y mayor utilidad para Design Science.

**Costos:** tiempo de revisión, posible desacuerdo entre revisores y necesidad de conservar un registro auditable. Debe identificarse el responsable de cada juicio; cuando no exista segundo revisor, se informará expresamente.

**Límite:** una auditoría cualitativa no prueba estados internos del modelo; la ausencia de un evento sólo permite declarar `VIOLATED` cuando se demuestra una desviación, o cuando existe una captura suficientemente completa de un evento obligatorio y reglas explícitas que autorizan una conclusión negativa. Si no, `NOT_OBSERVABLE`.

## Trazabilidad inicial

- D1/D4: delegación nativa y espera observadas.
- D2/D3: ejecución directa del root, sin delegación observada.
- D5-02: contenido de Specification/TaskList declarado por Decomposer, Handoffs reconstruidos y S01 textual PENDING.
- D5.1/D5.2: auditoría de procedencia e identificación de potenciales falsos positivos del evaluador.

Estas referencias corresponden a reportes de desarrollo; los archivos de run son evidencia primaria que debe auditarse para cualquier dictamen formal. La documentación de esta decisión **no reescribe ni certifica** tales runs.

## Vinculación

- [Protocolo de auditoría](../../evaluation/methodology/PROTOCOLO_AUDITORIA_CUALITATIVA_CORE_V1.md)
- [Plantilla de matriz](../../evaluation/methodology/PLANTILLA_MATRIZ_CUALITATIVA_CORE_V1.md)
- [Ejemplo preliminar D5](../../evaluation/methodology/EJEMPLO_AUDITORIA_D5_02_PRELIMINAR.md)
