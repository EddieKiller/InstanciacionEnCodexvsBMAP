# D30 — Verificación final de readiness pre-P0

**HEAD final auditado:** se fija en la salida final del preflight vinculado a este documento.  
**Rama:** `feature/codex_home_native_publication`  
**Dictamen:** `D30_FINAL_READINESS=NOT_VERIFIED`

Este documento audita el instrumento, no certifica conformidad de agentes y no
ejecuta el ensayo funcional pre-P0. No se ejecutaron P0, E1–E3 ni FeatureBench.

| Control | Resultado | Evidencia / limitación |
|---|---|---|
| Framework HEAD reproducible | PASS | `git rev-parse HEAD`; rama sincronizada con origin antes de las correcciones |
| Working tree limpio | PASS | Preflight final ejecutado sobre HEAD limpio |
| Task externa inmutable | PASS | `evaluation/pre_p0/cases/username-normalization/task.md`; `sha256:3e333d6693618e8078fcb505ab4c33dadf746eafef5d5b4dd89d5699b227931c` |
| Base Git exacta | PASS | Checkout live limpio en `3abfdb4a390a7f0a73305dcde899261cad721bca` |
| Configuración Windows efectiva | PASS | Reporte live final indicado en la sección Evidencia: `workspaceWrite`, `approvalPolicy=never`, `networkAccess=false`, writable root exacto |
| Protocolo App Server real | PASS | Live report: initialize, initialized, thread/start, turn/completed, history paginada, exit code 0 |
| Instrucciones cargadas | PASS | `initialize`/`thread/start` devolvió `instructionSources` con AGENTS.md aislado |
| Skills accesibles | PASS | Probe live leyó una Skill provisionada; no se infiere consumo por un especialista |
| Aislamiento D27 efectivo | PASS | Probe live final indicado en la sección Evidencia: publicación autorizada sí, raw/decisiones/config protegidos sin modificación |
| S01/S02 correctos | PASS | D29-02; decisiones auténticas y conjuntos formales exactos |
| Gate final canónico `S07/S08` | NOT_VERIFIED (live) | Implementación D30 y fixtures permiten el ID canónico; D29-02 emitió `S07`/`S08` separados como observación histórica. Falta una revisión final nativa. |
| Protección contra TOCTOU | PASS | `HumanDecisionStore.record` revalida snapshot; interactive_decision ya no refresca la revisión presentada |
| FEEDBACK y remediación | NOT_VERIFIED | Transporte final de FEEDBACK implementado; requiere ensayo controlado con Gate nativo nuevo |
| Cierre nativo verificable | NOT_VERIFIED | Runner observa `RUN_COMPLETED`, pero no se ejecutó aprobación final ni cierre real |
| Evidencia protegida completa | PASS instrumental | RunWorkspace, collector y copia de task separados según D27 |
| Gitlink accidental corregido | PASS | Entrada `160000` retirada del índice; `git submodule status` no reporta submódulos |
| CI del ejecutor D30 (`fa55ccf`) | PASS | GitHub Actions [44617167946](https://github.com/EddieKiller/agent-integration-framework-core-v1/actions/runs/44617167946): 329 tests PASS; no sustituye un run funcional real. |

## Corrección acotada posterior

- `--preflight-report` es obligatorio; su identidad de run, HEAD, task, target,
  base, limpieza y controles críticos PASS se valida antes de provisionar
  `CODEX_HOME` o crear un RunWorkspace. Las capacidades no expuestas, como
  `skills/list`, permanecen `NOT_VERIFIED` salvo que estén declaradas críticas.
- La reconstrucción append-only conserva la solicitud original, cada
  `GATE_REVIEW_UPDATED`, la revisión física actual, el feedback y el historial.
  Una actualización no abre otro Gate; solicitudes pendientes contradictorias
  detienen la decisión. El snapshot mostrado se vuelve a validar por identidad,
  revisión y digest físico antes de registrar una decisión.
- El Gate canónico es un único `S07/S08`. Los `S07` y `S08` separados de D29
  permanecen legibles como compatibilidad histórica distinta y no se fusionan;
  la discrepancia observada se conserva como hallazgo D22.
- `FEEDBACK` queda como evidencia humana transportable; una actualización nativa
  posterior exige una nueva decisión y no reutiliza una aprobación anterior.

Estas correcciones se validaron con pruebas unitarias y no constituyen un nuevo
ensayo funcional pre-P0, E1–E3, P0 ni FeatureBench.

## Correcciones aplicadas

- El preflight usa `[windows].sandbox = "unelevated"`, no un atributo
  inexistente dentro de `sandbox_workspace_write`.
- El runner valida reporte, HEAD, task digest, target, base SHA, controles
  críticos y obsolescencia antes de iniciar App Server.
- La revisión humana se registra contra el snapshot mostrado; cambios de bytes,
  conjunto, revisión o Gate pendiente son rechazados por el store existente.
- El Gate canónico final es un único `S07/S08` y FEEDBACK puede transportarse
  al mismo root para que Orchestrator gestione remediación; `S07`/`S08`
  separados permanecen legibles sólo como observación histórica no conforme.
- El gitlink accidental del checkout externo se retiró sólo del índice; el
  checkout físico se conserva y queda ignorado.

## Evidencia live

- Reporte: `.framework/live-preflight-<final-live-run-id>.json`
- Raw: `.framework/observer-runs/<final-live-run-id>/raw-appserver-events.jsonl`
- Estado: `.framework/observer-runs/<final-live-run-id>/observational-execution-status.json`
- Provisionamiento: `.framework/observer-runs/<final-live-run-id>/codex-home-provisioning.json`

El preflight final se conserva fuera del repositorio en la ruta entregada por el comando final;
su `critical_failure=false`, `framework_worktree=PASS`, `base_sha` y task
digest coinciden, y el reporte live está enlazado al mismo HEAD/checkout.

El probe live fue diagnóstico, no funcional: no solicitó Gates ni modificó el
checkout objetivo. El `NOT_VERIFIED` de Skills refleja una capacidad RPC no
expuesta/confirmada, no un PASS implícito.

## Actualización documental posterior al dictamen

El procedimiento operacional vigente se encuentra en [RUNBOOK_PRE_P0_APPSERVER.md](../../evaluation/pre_p0/RUNBOOK_PRE_P0_APPSERVER.md). Para comenzar el **primer ensayo funcional pre-P0** hay que obtener un **nuevo probe live** y un **nuevo preflight**, ambos ligados al HEAD definitivo, la tarea congelada y el checkout objetivo. El preflight anterior, ligado a `b3ac542`, sigue siendo evidencia histórica y no debe reutilizarse.

La validación CI de `fa55ccf` prueba las correcciones instrumentales con 329 tests; los nuevos commits documentales requieren revisión de su propio CI. La remediación y el cierre nativos reales aún no han sido observados. **Se conserva `D30_FINAL_READINESS=NOT_VERIFIED` hasta obtener evidencia real adicional.**
