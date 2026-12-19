# Core-V1 — Fase 1: cliente mínimo de Codex App Server

## Alcance y límite de evidencia

Esta ruta implementa **una ejecución de un turno del Orchestrator**, sin
programación de etapas ni selección de especialistas desde Python. La
coordinación se realiza mediante la configuración de agentes y herramientas
nativas de Codex. No reemplaza al ejecutor histórico
`scripts/run_core_v1_case.py`, ni ejecuta FeatureBench P0 formal.

La Fase 1 no reconstruye automáticamente Handoffs, Artifacts ni Gates, no
declara `RUN_COMPLETED`, y **no certifica conformidad**. La observabilidad
semántica y el seguimiento posterior de interacciones son asuntos de las
Fases 2 y 3. La telemetría raw se conserva ya mediante el transporte
preexistente.

## Decisiones y restricciones preservadas

- Se inicia `codex app-server --listen stdio:// --strict-config`.
- El root se crea persistente (`ephemeral=false`) desde el repositorio
  del framework, permitiendo que Codex cargue su configuración y
  `AGENTS.md`; el turno se dirige al checkout objetivo mediante `cwd`.
  **Debe comprobarse esta resolución de scaffolding en un smoke real**.
- La configuración `.codex/config.toml` se deja intacta: sandbox
  `workspace-write`, sin red, `approval_policy=never`,
  `max_concurrent_threads_per_session=1`, `max_depth=1`.
  No son restricciones neutrales; se registran en el manifiesto.
- Se valida que el checkout objetivo coincida con su SHA base y esté limpio
  *antes* de la ejecución para preservar reproducibilidad. No se
  introduce un gate semántico de conformidad durante la ejecución.
- El cierre del transporte no equivale al cierre normativo del proceso:
  es posible que el root reporte un bloqueo por Gate humano pendiente.
- Si el turno no completa, o falla el RPC, se preservan manifiesto,
  trazas disponibles y resultado técnico. No hay reintentos de etapas
  ni reparaciones automáticas de la actuación de los agentes.
- La salida incluye un marcador técnico
  `OBSERVATIONAL_EXECUTION_STOPPED`, distinto de `RUN_COMPLETED`.
- Tras el cierre técnico del turno raíz, el runner puede consultar
  `thread/read(includeTurns=false)` para cada child thread identificado en
  evidencia nativa. Esta consulta es observacional: no sincroniza, no libera
  especialistas y no altera las decisiones del Orchestrator.
- El lifecycle distingue la finalización del root turn, la captura de
  metadatos, el estado conocido/desconocido de los children y el cierre del
  proceso App Server. `ROOT_TURN_COMPLETED` no equivale a `RUN_COMPLETED`.
- `CAPTURE_FINALIZED` significa que terminó el procedimiento observacional
  previsto y no quedaron consultas fallidas dentro de su alcance; no significa
  que todos los especialistas hayan terminado ni que el proceso semántico se
  haya completado. Si una consulta falla, el resultado usa
  `CAPTURE_INCOMPLETE` y conserva el child en el inventario.
- `agentRole`, `parentThreadId` y demás metadatos son opcionales. Si no están
  presentes, se conserva la ausencia y no se inventa un RoleProfile.

## Preparación del smoke (NO FeatureBench P0)

En una terminal con Python y Codex CLI configurados:

```powershell
git checkout refactor/core-v1-passive-observability
python -m pip install -e ".[test]"
python -m pytest tests/test_observational_runner.py -q
codex --version
```

Preparar **un checkout objetivo separado**, en un commit Git limpio, y
un archivo UTF-8 de texto con una tarea de desarrollo pequeña y acotada.
Se evita ejecutar la selección formal congelada de FeatureBench en este paso.

Obtener el SHA base del checkout:

```powershell
git -C "C:\ruta\al\target" rev-parse HEAD
git -C "C:\ruta\al\target" status --porcelain
```

Ejecutar desde la raíz del framework:

```powershell
python scripts/run_observational_core_v1.py `
  --run-id H1-SMOKE-001 `
  --target-repo "C:\ruta\al\target" `
  --prompt-file "C:\ruta\al\smoke-task.txt" `
  --repository "owner/nombre-del-target" `
  --base-sha "<SHA-COMPLETO>" `
  --timeout 1200
```

Alternativamente puede proporcionarse un descriptor saneado mediante
`--task path/to/task.json` en lugar de
`--prompt-file/--repository/--base-sha`; esto **no** autoriza un run
formal FeatureBench hasta aprobar el hito previo.

Usar un `--run-id` nuevo para cada intento. Nunca se sobrescribe un run.

## Evidencia y aceptación

Bajo `.framework/runs/H1-SMOKE-001/`:

- `run-manifest.json`: entradas, configuración, hashes y baseline.
- `raw-appserver-events.jsonl`: mensajes del cliente y App Server.
- `thread-bindings.jsonl`: identidad inicial Orchestrator.
- `framework-events.jsonl`: inicio y cierre técnico.
- `observational-execution-status.json`: estado técnico del root y errores.
- `app-server-observational.stderr.log`: diagnósticos del App Server.

Comprobar la presencia de una llamada `thread/start`, una `turn/start`
y su respuesta o fallo. Si Orchestrator decide delegar, deben aparecer
llamadas nativas `spawnAgent`; **su ausencia no debe provocar un
despacho desde Python**. No confundir éxito técnico del turno con
cumplimiento de las obligaciones, ni con aprobación de Gates.

## Lo que aún necesita validación real

Se requieren logs del smoke para confirmar que Codex resuelve las
instrucciones `AGENTS.md`, RoleProfiles y Skills del framework cuando
`thread/start` y `turn/start` utilizan directorios diferentes, y
que la política de sandbox permite operar sobre el checkout objetivo.
También deben observarse la finalización/espera de especialistas y el
efecto del límite de un subagente concurrente. **Sin esa prueba real, la
Fase 1 está implementada pero no verificada como funcional end-to-end.**

## Revisión de separación operacional posterior a H1-SMOKE-002

H1-SMOKE-002 se ejecutó con el scaffolding de la revisión
`cbba6bdd183e697855f2c800848ee4be9a3e87b1`. Su evidencia original
permanece histórica y no debe reinterpretarse como una ejecución de esta
revisión posterior. La delegación nativa, la espera y el resultado funcional
se verificaron; la identidad `agent_role=decomposer` se corroboró con metadata
de rollout persistida, no directamente con los eventos JSON-RPC capturados.

Esta revisión conserva la responsabilidad de Orchestrator de esperar resultados
reales, gestionar especialistas y respetar Handoffs, Artifacts y Gates, pero
retira de `AGENTS.md` las instrucciones destinadas exclusivamente a facilitar
capturas instrumentales o calcular conformidad. También elimina del prompt
inicial del cliente las explicaciones sobre la implementación Python y su
observabilidad. Los RoleProfiles y Skills se mantienen sin cambios, al contener
instrucciones de actuación funcional. La instrumentación sigue siendo externa
a las instrucciones de los agentes y la evaluación sigue siendo offline.

No se altera el esquema normativo, la configuración de Codex, el cierre actual
del App Server ni la recuperación de metadatos. Estas últimas capacidades
siguen pendientes de una implementación específica y pruebas separadas.
