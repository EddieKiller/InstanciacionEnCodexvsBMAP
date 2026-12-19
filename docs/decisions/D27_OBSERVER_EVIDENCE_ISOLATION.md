# D27 — Aislamiento de evidencia primaria del observador

**Fecha:** 2026-11-18  
**Estado:** implementado y verificado en preflight acotado; no equivale a una garantía universal del entorno Windows.  
**Rama:** `feature/codex_home_native_publication`  
**Codex verificado:** `codex-cli 0.166.0`

## Decisión

La publicación nativa conserva `.framework/runs/<run-id>/` como raíz
escribible del Orchestrator. La captura primaria y los archivos de control del
observador se trasladan a una raíz hermana:

```text
.framework/
├── runs/<run-id>/                         # raíz adicional escribible
│   ├── artifacts/                         # publicación física nativa
│   ├── artifacts.jsonl                    # registro de Artifacts
│   ├── framework-events.jsonl             # declaraciones semánticas
│   └── thread-bindings.jsonl              # bindings publicados
└── observer-runs/<run-id>/                # collector/control, no writable_root
    ├── raw-appserver-events.jsonl         # evidencia primaria
    ├── run-manifest.json                  # identidad técnica
    ├── observational-execution-status.json
    └── codex-home-provisioning.json
```

No se agregan tipos PIM, `events.jsonl`, un materializador Python ni un
coordinador de etapas. Los nombres y esquemas operacionales se conservan.

## Problema y modelo de amenazas

Antes de D27, `writable_roots` se materializaba como el `run_dir` completo y
ese mismo directorio contenía `raw-appserver-events.jsonl`. Un Orchestrator
con acceso nativo al filesystem podía modificar, truncar o crear archivos en
la evidencia primaria. Una instrucción textual de no tocar raw no constituye
una frontera de seguridad.

La frontera de confianza queda así:

- el collector y el proceso Python escriben `observer-runs/<run-id>`;
- el Orchestrator puede escribir la raíz `runs/<run-id>` para Artifacts y
  declaraciones;
- HumanActor conserva la decisión de Gates por el canal operativo atribuible;
- la política Codex sigue siendo `approval_policy=never`,
  `sandbox_mode=workspace-write`, `network_access=false` y Windows
  `sandbox=unelevated`.

## Permisos efectivos verificados

El App Server usa como `cwd` el checkout objetivo, mientras la única raíz
adicional es la raíz de publicación del framework. La prueba correcta fue el
preflight `D27-CAPABILITY-20261118-05`:

- crear y leer `runs/<run-id>/native-write.txt`: permitido;
- crear `observer-runs/<run-id>/raw/native-write.txt`: rechazado por la
  política (`writing outside of the project; rejected by user approval
  settings`);
- crear `observer-runs/<run-id>/observer-control-test.txt`: rechazado por la
  misma política;
- anexar un archivo de prueba mediante `RawTraceCollector`: permitido;
- no se usaron elevación, `danger-full-access`, `--yolo` ni cambios ACL.

Una prueba previa con el checkout del framework como `cwd`
(`D27-CAPABILITY-20261118-01`) permitió escribir raw. Se conserva como
contraevidencia: demuestra que `writable_roots` no revoca la escritura de la
raíz de trabajo. La ejecución real debe mantener el checkout objetivo
separado del directorio de evidencia.

El preflight demuestra una denegación directa del runtime Codex, no una ACL
administrativa de Windows. No se afirma protección frente a un proceso que
obtenga privilegios externos al sandbox.

## Cambios implementados

- `RunWorkspace` separa `publication_dir` de `observer_dir`.
- `raw_events_path`, `manifest_path`, `status_path` y
  `provisioning_path` apuntan a `observer-runs/<run-id>`.
- Artifacts, eventos semánticos y bindings permanecen bajo `runs/<run-id>`.
- CODEX_HOME registra ambas raíces y solicita como `writable_root` solamente
  la raíz de publicación.
- El runner observacional y la materialización D5 usan las rutas del
  workspace, sin reconstruir eventos faltantes.
- El indexador conserva compatibilidad de lectura para runs históricos que
  aún usen la disposición anterior.

## Limitaciones

1. La protección depende de conservar `cwd` como checkout objetivo y de no
   agregar `observer-runs` a `writable_roots`.
2. El preflight es controlado y no prueba todos los comandos posibles ni
   todos los procesos auxiliares de Windows.
3. Los runs históricos no se mueven ni se reescriben.
4. La separación no convierte declaraciones semánticas en evidencia primaria
   ni mejora por sí misma la conformidad D21/D22.

## Compatibilidad metodológica

D27 modifica el instrumento de observación, no el comportamiento esperado de
los agentes. Se mantienen D21, D22, D26, las obligaciones v8, PIM/PSM y la
evaluación cualitativa. Un Handoff, Gate o Artifact observado como inválido
continúa siendo un hallazgo `VIOLATED`; no se repara post hoc.

La ruta hacia P0 sigue bloqueada hasta completar la reanudación nativa
S01 → S02, la decisión metodológica D21/D22 y la auditoría de un nuevo smoke.
D27 no ejecuta P0 ni E1–E3.
