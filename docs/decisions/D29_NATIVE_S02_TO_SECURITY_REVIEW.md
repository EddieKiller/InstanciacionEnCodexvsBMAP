# D29 — Continuación nativa desde S02 hasta S07/S08 PENDING

**Run final:** `D29-SMOKE-20261119-02`  
**Run diagnóstico preservado:** `D29-SMOKE-20261119-01`  
**Fecha:** 2026-11-19  
**Estado:** smoke exploratorio finalizado en `S07`/`S08` `PENDING`; P0, E1–E3 y FeatureBench no ejecutados.

## Resultado

El run final mantuvo un único proceso App Server, un único root thread y tres
turnos raíz: `01a1f4fa-cd7b-7352-a08f-41370281d349`.

Las decisiones humanas auténticas fueron registradas por `INVESTIGADOR`, con
confirmación terminal explícita:

- `S01 APPROVED`: Specification r1 `sha256:3c5647e363f3547a9ea2de8d49b00435c344bfb81a8433829e14777f8787fca7` y TaskList r1 `sha256:4f5f8623b3e5eba8cd8fec600df2fbf49d17d29c715efc19ecb4c57301cca3cc`.
- `S02 APPROVED`: Specification r1 anterior y TechnicalPlan r1 `sha256:e90aeab95f884f378ae9e1e31283ede6083f7086346a1a35aad90aca725f791f`.

Después de S02, el Orchestrator nativo ejecutó Decomposer, Architect,
Implementer, Verifier y SecurityAuditor, sin delegación de roles desde Python.
Architect no produjo SystemMap; por ello no se incluyó en el conjunto formal
de revisión S02.

## Artifacts finales

| Tipo | Revisión | Digest |
|---|---:|---|
| ChangeSet | r1 | `sha256:e29663028ec497356cc60285715f73c4d6cec5c9de54976f1add7fdee5cae6d1` |
| TestSuite | r1 | `sha256:46c5d4b2125535873755a876bab6928f6793174b993d8d3bd60069202aa6ebf5` |
| ExecutionTrace | r1 | `sha256:735c43238868b98094e72d0f7ade6c33907669c87f5b2901ac1c67d5270a0328` |
| SecurityReport | r1 | `sha256:e48008a75f58a1e21fcfb5aba4f17c31a927db1972fa6546a99971707277a5b0` |

El evento final solicitó ambos Gates `S07` y `S08` con estado `PENDING`. No se
registró aprobación humana ni `RUN_COMPLETED`.

## D22 y aislamiento

`D29-SMOKE-20261119-01` conserva una desviación del observador: tras S01
aprobado, el índice Python volvió a interpretar el evento histórico
`GATE_REQUESTED(S01,PENDING)` como pendiente y terminó antes de S02. El defecto
fue corregido en `pending_gate_ids` para considerar el último estado por Gate;
el run fallido y su evidencia no fueron reescritos. D29-02 es la repetición
con run_id y checkout nuevos.

El Architect de D29-02 también dejó constancia de que el snapshot canónico no
era legible desde su contexto; se conserva como hallazgo observacional D22,
sin sustituirlo por una afirmación de consumo.

La base congelada fue `3abfdb4a390a7f0a73305dcde899261cad721bca`. El checkout
final sólo contiene el cambio candidato de `username_utils.py`; D28 no fue
modificado.

## Evidencia primaria

- Raw App Server: `.framework/observer-runs/D29-SMOKE-20261119-02/raw-appserver-events.jsonl`
- Decisiones humanas: `.framework/observer-runs/D29-SMOKE-20261119-02/human-decisions.jsonl`
- Estado: `.framework/observer-runs/D29-SMOKE-20261119-02/observational-execution-status.json`
- Provisionamiento: `.framework/observer-runs/D29-SMOKE-20261119-02/codex-home-provisioning.json`
- Eventos: `.framework/runs/D29-SMOKE-20261119-02/framework-events.jsonl`
- Registro de Artifacts: `.framework/runs/D29-SMOKE-20261119-02/artifacts.jsonl`
- Artifacts físicos: `.framework/runs/D29-SMOKE-20261119-02/artifacts/`

El provisionamiento registra físicamente los Skills Core-V1 de decomposition,
architecture, exploration, verification y security-review. La evidencia de
consumo efectivo procede de los turnos nativos y sus productos, no de la mera
presencia de esos archivos. No se observó un canal separado de ProceduralMemory
en este smoke; no se infiere su uso.
