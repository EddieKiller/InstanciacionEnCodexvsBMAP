# D30 — Preparación del ejecutor nativo pre-P0

**Estado:** `D30_INSTRUMENT_READY=TRUE` — instrumento preparado; ensayo
end-to-end, P0, E1–E3 y FeatureBench no ejecutados.

## Arquitectura

`preflight_pre_p0_appserver.py` valida identidad, checkout, task, configuración,
referencias canónicas, RoleProfiles y Skills sin iniciar un run. El ejecutor
`run_pre_p0_appserver.py` reutiliza `AppServerClient`, `RunWorkspace`,
`provision_codex_home`, `HumanDecisionStore` y `NativeResumptionSession`.
Inicia exclusivamente:

```text
codex app-server --listen stdio:// --strict-config
```

El transporte conserva un App Server, CODEX_HOME, cwd, collector raw y root
thread. No crea Handoffs/Gates ni declara `RUN_COMPLETED`.

## Contrato de entrada

`--task-file` se lee como bytes UTF-8 exactos, se valida no vacío, se hashea y
se copia como `observer-runs/<run-id>/task.md`. El texto funcional se envía
sin instrucciones de coordinación; el envelope determinista sólo identifica
checkout, repositorio y `base_sha`. `task.md` no se registra como Artifact PIM.

## Gates y cierre

S01, S02, S07 y S08 se buscan en los eventos nativos y se muestran con sus
revisiones físicas y digests. S07 y S08 se procesan independientemente; sus
aprobaciones se transportan juntas sólo después de que ambas hayan sido
confirmadas. Rechazo, feedback y EXIT conservan el estado sin aprobación
automática. Tras ambas aprobaciones, el Orchestrator decide si declara
`RUN_COMPLETED`; Python sólo observa y registra el resultado.

## Skills y evidencia

El preflight distingue archivo provisionado, archivo accesible, Skill
descubierta por App Server y Skill efectivamente consumida. La presencia física
no prueba consumo; los productos y turnos nativos son la evidencia de uso. No
se asume una interfaz `skills/list` o `instructionSources` sin comprobar que la
versión instalada la exponga. ProceduralMemory no se infiere desde archivos o
memoria no observada.

La evidencia mantiene la frontera D27 entre `.framework/runs/<run-id>` y
`.framework/observer-runs/<run-id>`. Credenciales quedan fuera de reportes.

## Verificación D30

Se añadieron helpers de intención externa, continuidad de decisiones múltiples,
preflight, runner, caso sintético y runbook. La ejecución de preparación debe
verificarse con:

```powershell
python -m pytest -q
python -m compileall -q src scripts tests
git diff --check
git status --short
```

Los tests unitarios/mock no certifican un ensayo nativo end-to-end. El ensayo
real queda expresamente para una invocación posterior del investigador desde
Windows Terminal.
