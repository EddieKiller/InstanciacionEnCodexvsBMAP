# D28 — Reanudación nativa del Orchestrator desde S01 hasta S02

**Fecha:** 2026-11-19  
**Estado:** implementado y demostrado en smoke exploratorio; P0 no habilitado.  
**HEAD del smoke:** `a799af885e628dd5f095bfcf577f8e50d4753c0d`  
**Run:** `D28-SMOKE-20261118-03`

## Decisión técnica

Se seleccionó la alternativa A: un único proceso App Server permanece vivo
durante la revisión humana y recibe un segundo `turn/start` usando el mismo
`threadId` raíz. No se implementó recuperación desde una segunda sesión ni se
creó un segundo run.

```text
App Server process 1
  └── root thread 01a1f11d-950c-7510-9201-96228fbb822c
      ├── turn 01a1f11d-97f6-7f43-9574-b90f679e2f50  → S01 PENDING
      └── turn 01a1f124-c65a-7851-9420-d2e8711c7dfe  → S02 PENDING
```

El mismo proceso conservó el mismo `CODEX_HOME`, `cwd`, `run_id`, `base_sha`
y collector raw. La segunda llamada fue emitida sólo después de la
confirmación humana.

## Canal HumanActor

La interfaz terminal muestra el Gate pendiente, el contenido de Specification
y TaskList, sus referencias exactas y sus digests físicos. Exige identificador
explícito, elección, confirmación textual coincidente y relectura de Gate y
verificación de revisiones/digests antes de persistir.

La decisión se guarda en la zona protegida:

`.framework/observer-runs/<run-id>/human-decisions.jsonl`

La entrada de este run contiene `human_actor_id=INVESTIGADOR`,
`gate_id=S01`, `outcome=APPROVED`, `source_of_confirmation` igual a
`interactive_terminal_explicit`, Specification revisión 1 con digest
`sha256:547cc8c280ba64b3da8d1472522847c0b3c67b0a08be1b2acf3e6bb15f45e503`
y TaskList revisión 1 con digest
`sha256:19a65c81546663a62ebfb84f78603ef4b36449c35cbee19b5f2195d93609bbbf`.

Python transportó esa decisión y la incluyó en el input del siguiente turno.
No eligió Architect, Explorer ni ninguna otra delegación, y no escribió
`GATE_DECIDED`; esa declaración fue producida por el Orchestrator nativo.

## Resultado del smoke

El run terminó con `process_state=STOPPED` y código App Server `0`.

Especialistas observados:

- Decomposer: `01a1f11e-f88a-7d93-8bc5-2f13478573ff`;
- Architect: `01a1f125-98cd-7bd0-a462-08ced2f271a4`;
- Explorer, solicitado condicionalmente por Architect:
  `01a1f127-1043-7c31-9d5a-92cbb6c0244c`;
- Implementer, Verifier y SecurityAuditor: no ejecutados.

Artifacts publicados: Specification r1, TaskList r1, SystemMap r1 producido
por Explorer y TechnicalPlan r1 producido por Architect.

El Gate S02 fue solicitado como `PENDING` con Specification, TechnicalPlan y
SystemMap. No fue aprobado.

## Evidencia

- Raw App Server: `.framework/observer-runs/D28-SMOKE-20261118-03/raw-appserver-events.jsonl`
- Decisión humana: `.framework/observer-runs/D28-SMOKE-20261118-03/human-decisions.jsonl`
- Estado técnico: `.framework/observer-runs/D28-SMOKE-20261118-03/observational-execution-status.json`
- Eventos semánticos: `.framework/runs/D28-SMOKE-20261118-03/framework-events.jsonl`
- Artifacts: `.framework/runs/D28-SMOKE-20261118-03/artifacts.jsonl`

La captura contiene 4.474 filas raw, incluyendo ambos turnos del root y los
turnos de Decomposer, Architect y Explorer. D27 mantuvo raw, manifest,
status, provisioning y decisión humana fuera de la raíz escribible por el
agente.

El runner dejó inicialmente el marcador `PAUSED_AT_S01_PENDING` en el status
tras cerrar la continuación. Se corrigió únicamente ese metadato de control a
`CAPTURE_FINALIZED`, dejando un registro `status_correction` explícito; raw,
Artifacts y eventos semánticos no fueron modificados.

## Hallazgos D22

La suficiencia técnica de continuidad queda demostrada: mismo root, misma
sesión de proceso, decisión atribuible, captura continua y S02 PENDING.

Se conserva como hallazgo de fidelidad semántica/PSM una transición
`REQUEST_INFO` serializada en un campo de estado de Handoff que no pertenece
al enum congelado. Debe auditarse como desviación, no repararse por el harness.
Los Artifacts y eventos continúan contrastándose contra raw; una declaración
semántica no sustituye la evidencia nativa.

No se calcularon métricas agregadas ni se modificaron obligaciones v8.

## Limitaciones y próximos pasos

- D28 demuestra S01 → S02, no S02 → Verifier/SecurityAuditor ni S07/S08.
- `D28-SMOKE-20261118-01` y `02` conservaron fallos iniciales del adaptador
  de referencias; no contienen decisiones humanas ni continuaciones.
- El target generó un `__pycache__` no versionado durante la exploración
  nativa; no hubo cambio de código de aplicación atribuido al smoke.
- P0 y E1–E3 continúan deshabilitados hasta completar la continuación
  posterior, FeatureBench y el validador cualitativo final.
