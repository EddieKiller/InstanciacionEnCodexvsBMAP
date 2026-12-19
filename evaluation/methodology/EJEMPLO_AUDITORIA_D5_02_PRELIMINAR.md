# EJEMPLO HISTÓRICO — ANTERIOR A D22

> La evidencia e interpretaciones de este documento pertenecen a su fase original. No representa un resultado formal de la nueva ruta observacional y cualquier indicador agregado queda desplazado por D22.

# Ejemplo preliminar — Auditoría cualitativa de D5-02

**Run:** `H1-D5-S01-20261117-02`.  
**Estado:** lectura preliminar de los resultados técnicos comunicados durante D5–D5.2; **NO es reauditoría independiente** de las trazas raw. No se ejecutó el run ni se abrió su carpeta local desde esta revisión documental.  
**Normativa:** Core-V1 v8.  
**Objetivo:** ejemplificar cómo el juicio cualitativo evita confundir semántica reconstruida con actuación observada.

## Secuencia comunicada

| Evidencia reportada | Actuación | Consecuencia cualitativa |
|---|---|---|
| `raw:dece7fc72de241d19b056c92238111c8:976` | Orchestrator ejecutó `spawnAgent` hacia Decomposer | Delegación física respaldada |
| `raw:dece7fc72de241d19b056c92238111c8:1350` | Decomposer entregó Specification y TaskList con marcadores | Contenido atribuible al especialista |
| `raw:dece7fc72de241d19b056c92238111c8:1355` | Espera nativa correlacionable | Retorno/sincronización respaldado |
| `raw:dece7fc72de241d19b056c92238111c8:1684` | Orchestrator emitió solicitud textual de S01 PENDING | Decisión textual identificable, no aprobación |
| `framework-events.jsonl` | CHI01, CHI02 y `GATE_REQUESTED` materializados más tarde por Python | Persistencia posterior; no evidencia nativa independiente |

Según el reporte, `t_spawn=11:14:19`, `t_decomposer_result=11:14:44`, `t_root_result=11:14:57` y `t_persist=11:14:58`. Esos instantes deben verificarse contra la traza original antes de atribuir orden formal a cada publicación.

## Matriz preliminar de suficiencia

| Objeto / obligación | Respaldo que sí se reportó | Límite | Dictamen técnico preliminar |
|---|---|---|---|
| Delegación física hacia Decomposer | `spawnAgent` y metadata de rol | Envelope CHI01 reconstruido | **Demostrada como actuación nativa**; no implica que CH02–CH05 estén completamente probadas |
| CHI01 / CHI02 como Handoffs formales | Interacción y retorno físicos | `intent`, `purpose`, estado y parte de participantes definidos por Python posthoc | **No atribuir SATISFIED global automáticamente**; aplicar rúbrica por obligación/atributo |
| Specification / TaskList (CA01/CA02) | Output atribuible a Decomposer; IDs, refs y digests registrados | Publicación persistida después del output | **Contenido y productor respaldados**; verificar publicación y refs al auditar fuentes primarias |
| CH08 | Correlación `spawn`/`wait` con threads | Verificar unicidad y pareja exacta | **Candidato a SATISFIED**, no conclusión automática |
| CG01 / S01 | Solicitud textual explícita + Gate PENDING serializado con refs | Validar refs exactas, momento y solicitante; no API de Gate nativa | **Solicitud respaldada textualmente**; resultado por obligación sujeto a fuente primaria |
| ST01 | Ejecución inicial de Decomposer | Runner no representa íntegramente el inicio metodológico como etapa | **NOT_OBSERVABLE** reportado anteriormente; revisar posible evidencia alternativa |
| CG07 / CV01 | No se inició Architect y S01 quedó pendiente | Requiere verificar completitud de captura | **Sin bypass observado**; no implica que S01 esté aprobado |

**Importante:** esta tabla describe hechos reportados y posibles dictámenes; no reemplaza la matriz exhaustiva de obligaciones ni crea clasificaciones definitivas `SATISFIED/VIOLATED` cuando la fuente original no fue examinada.

## Resultado y siguientes pasos

La evidencia reportada es compatible con un proceso inicial parcialmente ejecutado nativamente y parcialmente serializado después. No se observó aprobación humana ni ejecución de Architect. El evaluador anterior presentó posibles falsos positivos de Handoff al tratar envelopes reconstruidos como prueba semántica completa.

Para una auditoría validada: abrir y verificar cada `evidence_ref`, comprobar digests y decisiones, recorrer todos los IDs de obligaciones v8, registrar contraevidencia y documentar discrepancias con el analizador. No alterar el run histórico.

**No se puede usar este ejemplo para declarar éxito del Pilot ni conformidad global del proceso.**
