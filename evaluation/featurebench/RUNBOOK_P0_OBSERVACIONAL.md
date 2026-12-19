# P0 observacional — runbook de preparación (D21/D22/D26/D27)

**Estado:** METODOLOGÍA APROBADA el 2026-11-18 por decisión expresa del
investigador; **IMPLEMENTACIÓN TÉCNICA INCOMPLETA — NO EJECUTAR P0 TODAVÍA**.

**Autoridad metodológica:** [enmienda aprobada D21/D22](../methodology/ENMIENDA_PREPILOT_METODO_CUALITATIVO_D22.md),
[decisión D21](../../docs/decisions/D21_AGENT_LED_COORDINATION_PASSIVE_EVIDENCE.md),
[decisión D22](../../docs/decisions/D22_EVALUACION_CUALITATIVA_SIN_METRICAS_AGREGADAS.md),
[protocolo cualitativo](../methodology/PROTOCOLO_AUDITORIA_CUALITATIVA_CORE_V1.md)
y obligaciones v8 congeladas. Este documento no cambia el PIM/PSM.

## 1. Alcance y distinción formal

El [runbook histórico](RUNBOOK_P0.md) utiliza Python para seleccionar
etapas y exige métricas C_d/E_d y criterios C1–C9 de otra ruta. No es el
procedimiento válido para producir evidencia formal D21/D22 mientras
no exista una adaptación implementada y verificada.

La enmienda aprobada establece **cómo se evaluará** el futuro Pilot,
no demuestra que exista un runner E2E observacional ya listo. No se debe
etiquetar como P0 un smoke D26/D27, ni reescribir evidencias antiguas.

En el futuro P0:
- Orchestrator nativo decide secuencia, delegaciones y publicaciones;
  Python no programa roles ni inventa Handoffs/Gates.
- El observador conserva evidencia raw primaria independiente y
  eventos semánticos declarados por los agentes, distinguiendo procedencia.
- Se audita cada obligación v8 aplicable: SATISFIED, VIOLATED,
  NOT_OBSERVABLE o NOT_APPLICABLE, con evidencia y contraevidencia,
  sin scores ni vectores agregados C_d/E_d.
- La correspondencia estática PIM→PSM se evalúa separadamente.
- El ChangeSet final se reconstruye desde base_sha y FeatureBench
  evalúa la candidata exacta como oracle funcional independiente.

**Una violación de esquema, digest o lifecycle es un resultado
observacional legítimo**, no una orden automática de instruir a los
agentes hasta obtener SATISFIED. Las deficiencias de captura, integridad,
decisión humana y aislamiento de datos sí comprometen la capacidad de
evaluar y deben recibir tratamiento instrumental.

## 2. Condiciones previas para habilitar ejecución P0

1. **Baseline verificable:** HEAD limpio y versionado, digests del
   scaffolding, contratos, Codex/runtime, método y evaluación fijados
   antes del primer P0, sin mezclar runs ni versiones.
2. **Evidencia protegida:** conservar D27 `.framework/runs/<id>` como
   publicación nativa y `.framework/observer-runs/<id>` como captura
   reservada; verificar `cwd` = checkout objetivo y writable roots.
   Probar lectura/escritura autorizada y denegación sobre raw.
3. **Continuación humana auténtica:** S01 PENDING → revisión y decisión
   atribuible → reanudación del mismo proceso → S02 PENDING;
   S02 y S07/S08 igualmente requieren HumanActor real. Rechazo
   y ausencia de decisión deben detener la ruta normal sin síntesis.
4. **Recorrido de desarrollo:** Implementer, Verifier y SecurityAuditor
   se ejecutan por decisiones del Orchestrator. TestSuite,
   ExecutionTrace, ChangeSet y SecurityReport deben conservar
   productor, evidencia física y anomalías observadas.
5. **Captura completa:** thread/turn/item y RPC raw, estado de
   captura, identidad de Agents, contenido físico, hashes y
   revisión efectiva; todo `NOT_OBSERVABLE` debe explicarse
   individualmente. Sin inferencias de consumo interno del modelo.
6. **FeatureBench separado:** descriptor P0 sanitizado, Codebase
   en base_sha exacto, credenciales protegidas, gold/test ocultos
   fuera del contexto agente, prediction vinculada al patch final,
   oracle externo y reportes originales resguardados.
7. **Reportes y validador de salida:** sustituir formalmente los
   criterios técnicos históricos incompatibles por suficiencia de
   instrumentación, fidelidad de evidencia y trazabilidad. No usar
   métricas C_d/E_d como condición de salida ni demandar
   satisfacción de todas las obligaciones para considerar ejecutable
   un Pilot técnicamente observable.
8. **Revisión de método:** identificar evaluador(es), procedimiento
   para desacuerdos, caso P0, alcance y limitaciones antes de E1–E3.

## 3. Próximos incrementos (no son comandos de Pilot)

**D28 — S01→S02:** implementar reanudación de Orchestrator mediante
el mismo thread raíz persistente u otro turno correlacionado; registrar
decisión humana real sobre revisiones exactas; conservar D27 y
solicitar S02 PENDING si Orchestrator así procede. El smoke D28
debe conservar también rutas de rechazo, feedback y ausencia de
aprobación. Que S02 no aparezca es hallazgo, no autorización para
fabricarlo.

**S02→S07/S08:** implementar continuación por decisión humana,
observación de ChangeSet/TestSuite/ExecutionTrace y SecurityReport,
sin forzar un FAIL, PASS o cadena de Handoffs.

**FeatureBench + cierre:** integrar export de patch exacto,
evaluación externa, auditoría cualitativa y archivo de evidencias.
No ejecutar código histórico de P0 por conveniencia si cambia las
semánticas aprobadas.

La ruta instrumental conserva dos identidades: el `ChangeSet` lógico y el
`EvaluationPatch` Git del checkout final, capturado después de `RUN_COMPLETED`.
La exportación comprueba la decisión humana explícita y reproduce el parche
en un clon limpio. Una revisión contradictoria puede revisarse mediante una
decisión observacional sobre bytes preservados; esa decisión y el parche no
convierten en conforme el `ChangeSet`. El parche funcional excluye rutas de
pruebas identificables, conserva el árbol completo como evidencia y enumera
las exclusiones sin inferir quién escribió cada prueba.

Una ejecución con S07 y S08 separados puede aportar una candidata funcional
si ambos Gates reales fueron aprobados sobre los mismos Artifacts íntegros y
el cierre nativo quedó corroborado. El manifiesto indica
`closure_mode=SPLIT_NONCANONICAL` y conserva ambas decisiones. Esta ruta no
reinterpreta esos Gates como el Gate canónico `S07/S08`; D22 evalúa la
desviación y cualquier duplicación de `RUN_COMPLETED` por separado.

## D29 — Continuación S02→S07/S08

D29 quedó demostrado en smoke exploratorio con el mismo proceso App Server y
root thread: decisiones S01/S02 auténticas, publicación nativa de
ChangeSet/TestSuite/ExecutionTrace/SecurityReport y S07/S08 `PENDING`. D29 no
es P0, no aprueba Gates finales y conserva sus desviaciones como D22. Ver
[decisión D29](../../docs/decisions/D29_NATIVE_S02_TO_SECURITY_REVIEW.md).

## 4. Criterio de salida de los smokes pre-P0

Se informan por separado:
- funcionamiento de las herramientas y continuidad del runtime;
- autenticidad y recuperabilidad de la evidencia nativa;
- decisiones humanas verificables, incluyendo rechazos y bloqueos;
- comportamiento observado de agentes y publicaciones;
- juicios cualitativos por obligación (sin promedios);
- incompatibilidades con el PSM y limitaciones de observación.

**No exigir conformidad perfecta del agente**. Sí exigir que el
resultado sea interpretable con evidencia suficiente, sin aprobaciones
falsas, sin pérdida de raw y sin fuga de información del oracle.
Conservar cada run histórico sin modificación y asignar nuevo run_id
a toda repetición.

## 5. Activación del Pilot

**P0 NO HABILITADO.** Este runbook de preparación deberá convertirse
en instrucciones ejecutables sólo cuando D28 y la continuación
posterior, el validador de salida cualitativo, la protección
de evidencia y la integración FeatureBench estén implementados
y demostrados sobre el HEAD y entorno finales.

Una vez ejecutado P0 se tomará la decisión explícita de suficiencia
técnica y, sólo entonces, se congelará el baseline para E1–E3.
