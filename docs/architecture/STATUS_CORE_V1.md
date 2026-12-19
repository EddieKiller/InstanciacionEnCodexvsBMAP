# STATUS — Core-V1

Este documento es informativo y no reemplaza la precedencia normativa de MANIFEST_CORE_V1_FINAL.md.

## Baseline de diseño

| Elemento | Versión vigente | Estado |
|---|---|---|
| CIM | v4 | canónico |
| PIM Domain | v5 | final/canónico |
| PIM Sequence | v5 | final/canónico |
| Transformación PIM→PSM Codex | v2 | frozen/canónica |
| Serialización operacional | v3 | frozen/canónica |
| Runtime identity / RunManifest | v3 | frozen/canónica |
| Obligaciones de conformidad | v8 | final/canónicas |

## Scaffolding operacional

Materializado:

- Orchestrator mediante root thread + AGENTS.md;
- RoleProfiles mediante .codex/agents/*.toml;
- ProceduralMemory reutilizable mediante .agents/skills/*;
- IOContract y AccessPolicy mediante .framework/contracts.toml;
- Handoff, Context, Gate y ArtifactRegistry;
- Codebase externo e inmutable como Artifact r1;
- ThreadBindingRegistry;
- Codex App Server client/runtime;
- separación Implementer/Verifier;
- verification workspace y TestSuite producida por Verifier;
- SecurityAuditor y SecurityReport;
- flujo de feedback/remediación de S07/S08;
- cierre explícito posterior a Gate final aprobado.

## Instrumentación/evaluación

Materializado:

- RawTraceCollector;
- EventNormalizer;
- ROLE_ARTIFACT_INPUT_OBSERVED;
- reconstructibilidad de ChangeSet;
- SECURITY_AUDIT_RECORDED;
- ConformanceAnalyzer v8 para C_stage, C_handoff, C_artifact, C_gate y C_contract;
- CV01–CV06;
- observabilidad de ST03, CA13 y retornos CH08 mediados físicamente por Orchestrator;
- frontera sanitizada hacia FeatureBench;
- export de prediction y wrapper externo de fb eval;
- reportes FeatureBench nativos aislados fuera de Git y resultados funcionales sanitizados;
- criterio C9 ligado al ChangeSet final revisado por S07/S08, export de prediction,
  copia efectivamente enviada a FeatureBench, instancia, completitud y digests;
- distinción entre INPUT presentado e INPUT cuyo consumo fue realmente observado:
  `CC01` queda NOT_OBSERVABLE sin prueba independiente de consumo;
- validación C1–C7 con JSON Schemas, integridad de bindings y referencias,
  todas las obligaciones v8, métricas recalculadas y cobertura CV01–CV06;
- scripts de freeze post-P0 y validación estricta del SHA y digests en E1–E3;
- archivado seguro de la evidencia nativa del oracle fuera de Git;
- validación automática de criterios técnicos de salida P0;
- archivado curado de evidencia.

## Evidencia sintética

El checkpoint sintético anterior validó localmente:

- suite del framework: 55 tests PASS en el HEAD de ese checkpoint;
- ciclo Verifier FAIL → corrección → PASS;
- SecurityAuditor real;
- SecurityReport;
- ST07/ST08;
- CHI11/CHI12;
- CA09/CA15;
- S07/S08 PENDING;
- ausencia de modificaciones del candidato por SecurityAuditor.

Después de ese checkpoint se agregaron nuevas capacidades pre-P0 y nuevos tests.
Por tanto, el número 55 passed no valida el HEAD actual.

## Estado actual

**Pre-Pilot con CI unitario aprobado; P0 real aún no ejecutado.**

Los defectos de observabilidad CV05, CH08, C9 y C1–C7 identificados
antes de P0 tienen correcciones y pruebas automatizadas. La corrección v8 de CV05
superó 93 pruebas unitarias antes del ajuste documental de versiones.

**Observabilidad de INPUT (mejora pre-P0):** el runner conserva
`ROLE_ARTIFACT_INPUT_PRESENTED` cuando únicamente entregó instrucciones.
Tras el turno del especialista consulta `thread/read(includeTurns=true)`
de la misma instancia para buscar el contenido completo de un Artifact
publicado, comparando su SHA-256; para Codebase reconoce un subconjunto
acotado de comandos de lectura nativos finalizados en el checkout correcto.
Si alguna vía se acredita mediante telemetría, registra
`ROLE_ARTIFACT_INPUT_OBSERVED` con método y `raw:evidence_ref`.
El validador C4 vuelve a comprobar esa evidencia nativa, no confía sólo
en el evento semántico. Los accesos que no pueden demostrarse siguen
como `NOT_OBSERVABLE`; no se altera el criterio C6 ni se fuerza el
comportamiento del agente.

**Validación pendiente:** el smoke de protocolo reproducible está
automatizado en CI y tiene casos negativos de falso positivo, pero
esta ejecución no equivale a un smoke autenticado de Codex 0.166.0
en un entorno real. Se añadió el script live para comprobar el
formato real de las entradas de subagentes antes del Pilot P0.

Antes de iniciar P0 deben comprobarse sobre el HEAD exacto:

    python -m pytest -q
    git diff --check
    git status --short

y ejecutar el preflight formal descrito en
evaluation/featurebench/RUNBOOK_P0.md. CI no sustituye la ejecución
real de Codex App Server, los Gates humanos ni el evaluator Docker.

## Estado D21–D28 / enmienda formal aprobada

El investigador aprobó expresamente el **2026-11-18** la enmienda
metodológica D21/D22 para el futuro P0/E1–E3: proceso coordinado
nativamente por Orchestrator y juicio cualitativo por obligación v8,
sin vectores ni scores agregados. La aprobación **no activa** el
`run_core_v1_case.py` histórico como ejecutor del método aprobado ni
acredita un P0 completado.

D26 observó publicación nativa de Specification/TaskList y S01 PENDING.
D27 separó evidencia primaria bajo `.framework/observer-runs/<id>`
de publicaciones nativas en `.framework/runs/<id>`, con una prueba de
permisos acotada. Persisten condicionantes de `cwd` y sandbox.

**Próximo incremento D28:** Gate S01 con decisión real de HumanActor,
reanudación nativa hasta S02 PENDING y auditoría cualitativa; no imponer
Handoffs/Gates sintéticos. Posteriormente se requiere recorrido completo,
FeatureBench y adaptación del runbook/validadores P0 antes del Pilot formal.
Referencias: [enmienda aprobada](../../evaluation/methodology/ENMIENDA_PREPILOT_METODO_CUALITATIVO_D22.md),
[runbook observacional](../../evaluation/featurebench/RUNBOOK_P0_OBSERVACIONAL.md).
Este estado informativo no reemplaza el baseline congelado.

## Superficie experimental

D29 completó un smoke exploratorio con un proceso App Server y root thread
continuos desde S01 hasta S07/S08 PENDING. Publicó ChangeSet, TestSuite,
ExecutionTrace y SecurityReport; no habilita P0 ni aprueba los Gates finales.
Detalle: [D29](../decisions/D29_NATIVE_S02_TO_SECURITY_REVIEW.md).

D30 deja preparado el ejecutor independiente, el preflight, el caso sintético
externo y el runbook Windows; `D30_INSTRUMENT_READY=TRUE` no equivale a P0
habilitado ni a un ensayo end-to-end ejecutado.

Los runs formales se ejecutan mediante:

    Core-V1 Python control plane
        -> codex CLI app-server
        -> scaffolding versionado

No mediante la extensión Codex de VS Code y no mediante fb infer.

FeatureBench actúa únicamente como oracle externo posterior al cierre:

    final approved ChangeSet
        -> prediction JSONL
        -> fb eval

La herramienta/editor utilizado para construir el scaffolding antes de
congelarlo no es una variable experimental. Lo que se congela y evalúa es el
contenido versionado del repositorio.

## Después de P0

Si P0 cumple los criterios técnicos de salida:

1. congelar SHA exacto del framework;
2. congelar versiones/digests observados;
3. archivar evidencia P0;
4. ejecutar E1, E2 y E3 con scripts/run_core_v1_case.py y el mismo SHA;
5. no realizar ajustes específicos por resultado entre casos formales.

El repositorio sigue siendo not yet Pilot-validated hasta completar P0.

## Validación reciente

Los commits pre-P0 de instrumentación corrigieron retorno CH08, referencias raw
entre sesiones, reconstrucción de ChangeSet (archivos nuevos incluidos),
distinción pilot/experiment y frontera del oracle FeatureBench.
GitHub Actions verificó las correcciones iniciales y la integración del oracle
antes de la última actualización documental; esto no reemplaza el preflight
local ni la ejecución formal P0 sobre un checkout del benchmark.

CV05 v8 distingue la revisión humana del cierre: solicitar S07/S08
como PENDING con hallazgos críticos es correcto y no constituye CV05.
Una aprobación o completitud con riesgos críticos sin mitigar sobre
las revisiones exactamente auditadas sí constituye violación. Las
aprobaciones inseguras históricas permanecen registradas. La redacción
v7 se conserva como antecedente y D19 explica la aclaración normativa.

El baseline congelado se obtiene mediante
`scripts/freeze_core_v1_baseline.py` sólo después del éxito técnico de
P0; los preflights E1–E3 comprueban SHA, versiones y digests.
Los reportes nativos sensibles deben conservarse con
`scripts/archive_private_oracle.py` en un volumen seguro externo al repo.

## Smoke de observabilidad de Artifact INPUT

Prueba determinista de contrato nativo (sin modelo, usada en CI):

    python scripts/smoke_core_v1_input_observability.py

Prueba de integración live en una máquina autenticada con Codex CLI
0.166.0 (no requiere FeatureBench ni ejecuta P0):

    python scripts/smoke_core_v1_input_observability_live.py --run-id SMOKE-INPUT-LIVE

El script live conserva trazas bajo
`.framework/runs/SMOKE-INPUT-LIVE/` (ignorado por Git) e informa
`INPUT_STATE=OBSERVED` cuando el input exacto aparece en el
child thread. Devolver `NOT_OBSERVABLE` no equivale a error del
agente; puede indicar que el root resumió contenido, un cambio de
formato o una limitación legítima de la API. Revisar telemetría
conservada antes de ajustar instrumentos, sin ajustar criterios a
los resultados funcionales del Pilot. No se han verificado sesiones
live en el entorno automatizado de GitHub Actions.

## Corrección pre-P0 de sincronización nativa (11-11-2026)

El primer smoke live de Codex 0.166.0 mostró
`spawnAgent` completado y un `turn/started` de Architect, seguido de
`turn/completed` de Orchestrator sin `turn/completed` del especialista.
La traza contenía **sólo spawnAgent y no wait_agent**. No prueba un
fallo por `max_concurrent_threads_per_session = 1`: Architect sí arrancó.

La corrección actual refuerza el contrato de coordinación del Orchestrator
en todas las fases: esperar con `wait_agent` el resultado real, procesarlo
antes del resultado raíz y cerrar el especialista terminado con
`close_agent` en V1 para liberar el único cupo. El runtime exige un
wait nativo atribuible y una terminación observable del child antes de
devolver el dispatch; detecta eventos tardíos por orden de captura raw.
No declara éxito por `spawnAgent` ni porque el root haya terminado.
La excepción conserva evidencia y no registra un Handoff completado.

**Comprobación:** unit tests y smoke con protocolo simulado en CI.
El nuevo smoke live puede ejecutar dos roles en la misma sesión con
`--check-sequential`, comprobando el cierre/reuso bajo el límite 1.
No constituye todavía comprobación live exitosa; se requiere nueva
ejecución autenticada con Codex 0.166.0 antes de declarar P0 listo.

```powershell
python scripts/smoke_core_v1_input_observability_live.py --run-id SMOKE-INPUT-JOIN-02 --check-sequential
```

## Hallazgo adicional del smoke autenticado: thread no cargado

El nuevo smoke real, después de incorporar `wait_agent`, avanzó hasta
`runtime.dispatch_specialist` pero `thread/read(includeTurns=false)`
de Architect produjo error nativo `-32600 thread not loaded`. La
hipótesis de cierre prematuro se basa en la secuencia anterior que
pedía `close_agent` antes de que Python recuperara la metadata e
INPUT de ese thread: una finalización/evicción anticipada vuelve
inaccesible ese thread mediante `thread/read`. El log recibido no
incluyó los eventos `closeAgent`; confirmar su presencia requiere
revisar la traza raw de esa ejecución.

Se corrigió la secuencia: la delegación exige esperar el resultado real,
pero **prohíbe cerrar antes de la observación**; el control plane lee
`thread/read`, preserva el resultado y solo después inicia un
nuevo turno de limpieza en Orchestrator para invocar `close_agent` en
V1. La terminación del turno de limpieza no reemplaza el resultado
del especialista. La prueba automatizada considera errónea cualquier
`closeAgent` en el turno de delegación.

CI solamente valida un protocolo simulado. El requisito live continúa:
repetir con un nuevo run ID y `--check-sequential` antes de P0.

## Diagnóstico confirmado de CC01: threads efímeros

En el smoke autenticado `SMOKE-INPUT-JOIN-03`, la sincronización nativa
funcionó: se observaron `wait_agent`, `close_agent` y la ejecución
secuencial de Architect y Decomposer con un solo slot. Sin embargo,
`INPUT_STATE=NOT_OBSERVABLE`. El diagnóstico de la respuesta JSON-RPC
de `thread/read(includeTurns=true)` reveló el error exacto:
`ephemeral threads do not support includeTurns`.

La causa en Core-V1 era `CoreV1Runtime.start_root(ephemeral=True)` por
defecto. El nuevo default es **`ephemeral=False`**, también explicitado
en el smoke live. El hijo debe conservar un historial legible; el nuevo
smoke presenta `ROOT_EPHEMERAL`, `CHILD_EPHEMERAL` y
`NATIVE_INPUT_TEXT_COUNT` para verificar el comportamiento real.
No se presupone que el Artifact haya sido consumido; solo una entrada
nativa del child con la revisión íntegra y el digest correcto acredita
`CC01`. Se mantienen C6 y las verificaciones independientes de C4.

**Tradeoff:** los threads persistentes pueden guardar instrucciones,
entradas y resultados en el historial local de Codex fuera de
`.framework/runs`. Se deben aplicar las medidas de protección y
retención de datos pertinentes a la ejecución experimental. La
autorización de un thread no efímero no autoriza incluir secretos.
Codex 0.166.0 sigue requiriendo validación live antes de P0.

## Live JOIN-04: persistent history available, exact INPUT still undecidable

El smoke autenticado `SMOKE-INPUT-JOIN-04` sobre commit `3ece831`
confirmó `ROOT_EPHEMERAL=False`, `CHILD_EPHEMERAL=False`,
`NATIVE_INPUT_TEXT_COUNT=1`, `WAIT_EVIDENCE`, `CLOSE_EVIDENCE`,
`SEQUENTIAL_DISPATCH=PASS` y cierre del segundo Decomposer.
Sin embargo `INPUT_STATE=NOT_OBSERVABLE`: un mensaje de entrada
atribuible no equivale a demostrar que contiene la totalidad exacta del
Artifact publicado.

Antes de ajustar el protocolo, ejecutar el inspector **offline**
sobre el run existente:
```powershell
python scripts/inspect_core_v1_input_live.py --run-id SMOKE-INPUT-JOIN-04
```
Imprime solo coincidencias booleanas y longitudes; no imprime el
contenido nativo, sentinel ni Specification. Distingue digest local
alterado, diferencias de saltos de línea, mensaje parcial y entrada
íntegra. Los diagnósticos normalizados NO son prueba de conformidad:
`CC01` y `C6` conservan su criterio nativo independiente.

## Live JOIN-04: reformateo de extremos de línea confirmado

El inspector offline del run `SMOKE-INPUT-JOIN-04` devolvió
`SPEC_DIGEST_MATCH=True`, `CHILD_INPUT_TEXT_COUNT=1`,
`SPEC_SENTINEL_PRESENT=True`, `SPEC_HEADER_PRESENT=True`,
`SPEC_BODY_PRESENT=True`,
`EXACT_SPEC_SUBSTRING=False`, `EOL_NORMALIZED_SPEC_SUBSTRING=False`
y `LINE_TRIMMED_SPEC_SUBSTRING_DIAGNOSTIC_ONLY=True`.
Se conserva `ROLE_ARTIFACT_INPUT_PRESENTED` como el evento histórico.

Se incorpora una **segunda evidencia con nombre distinto de exactitud**:
`NATIVE_CHILD_INPUT_SPEC_LINE_EDGE_EQUIVALENT`, aplicable solo a
`Specification` de prosa simple sin marcas sensibles a indentación
(bloques de código, código indentado, tablas, saltos Markdown forzados).
Exige revisión publicada intacta y digest exacto, thread/turn completados,
`thread/read(includeTurns=true)` correlacionado con la sesión/RPC y
todas las líneas completas del Artifact consecutivas y en orden,
permitiendo exclusivamente diferencias de blancos al principio/final
de cada línea y saltos CRLF/LF. No elimina, altera ni reordena palabras,
ni compara fragmentos en medio de una línea. Un original que contenga
formato sensible sigue siendo `NOT_OBSERVABLE` salvo coincidencia exacta.

Esta evidencia prueba entrega de la interfaz INPUT al child, **no**
comprensión interna del modelo y **no** coincidencia byte-a-byte.
No cambia las obligaciones CC01, C6 ni el PIM. C4 recomputa desde raw,
incluido el mismo `observation_method`. Una clasificación offline de
JOIN-04 no reescribe los FrameworkEvents históricos; hace falta un
nuevo smoke live para producir el nuevo evento.

## Smoke live autenticado JOIN-05: mecanismo de INPUT verificado

El 11-11-2026, el operador ejecutó con Codex App Server real
`SMOKE-INPUT-JOIN-05` en el commit
`805f0c63baea1c4adb813ec54a794b3bc46b0cee`.
Salida comunicada:

- `SURFACE=LIVE_CODEX_APP_SERVER`
- `ROOT_EPHEMERAL=False`, `CHILD_EPHEMERAL=False`
- `NATIVE_INPUT_TEXT_COUNT=1`
- `INPUT_STATE=OBSERVED`, `RESULT=PASS`
- `SEQUENTIAL_DISPATCH=PASS`, `SECOND_ROLE=decomposer`
- `WAIT_EVIDENCE=raw:194557f4da214a29a1dfef517ec8f0f2:899`
- `RAW_EVIDENCE=raw:194557f4da214a29a1dfef517ec8f0f2:958`
- `CLOSE_EVIDENCE=raw:194557f4da214a29a1dfef517ec8f0f2:1002`
- `SECOND_WAIT_EVIDENCE=raw:194557f4da214a29a1dfef517ec8f0f2:1176`
- `SECOND_CLOSE_EVIDENCE=raw:194557f4da214a29a1dfef517ec8f0f2:1260`

La salida establece un PASS del smoke real del mecanismo de observabilidad
de INPUT y del ciclo secuencial con concurrencia 1. La traza raw completa
está únicamente en la máquina ejecutora bajo
`.framework/runs/SMOKE-INPUT-JOIN-05/`; este documento registra la
salida reportada por el operador, no constituye un reanálisis independiente
de esos bytes. Una inspección posterior del `framework-events.jsonl` local
confirmó un evento `ROLE_ARTIFACT_INPUT_OBSERVED` con:
- `role=architect`, `artifact_id=A:Specification:OBS`
- `observation_method=NATIVE_CHILD_INPUT_SPEC_LINE_EDGE_EQUIVALENT`
- `evidence_ref=raw:194557f4da214a29a1dfef517ec8f0f2:958`

Por tanto, el PASS live acredita entrada nativa de la Specification
bajo equivalencia limitada a los márgenes de línea; no prueba
transferencia byte-a-byte ni comprensión interna.
El archivo raw completo no ha sido auditado en este entorno.
No confundir este PASS con P0/FeatureBench o C6 de un run formal.
Comando reproducible para confirmar el método:
```powershell
Get-Content ".framework\runs\SMOKE-INPUT-JOIN-05\framework-events.jsonl" |
    ForEach-Object { $_ | ConvertFrom-Json } |
    Where-Object { $_.event -eq "ROLE_ARTIFACT_INPUT_OBSERVED" } |
    Select-Object event,role,artifact_id,observation_method,evidence_ref |
    Format-List
```

## Preflight Windows 3.12: hallazgos y correcciones de instalación

El 11-11-2026, en PowerShell de Windows, el operador confirmó
Python 3.12.10, Codex CLI 0.166.0 y Docker con `OSType=linux`.
Instaló `featurebench==0.3.0` en el entorno local `.venv`.
En el HEAD `19afc31`, pytest devolvió `127 passed, 1 failed`:
`test_changeset_reconstruction_preserves_added_deleted_and_binary_files`
falló al aplicar un patch Git con CRLF de Windows, mostrando
`git diff header lacks filename information`. Además,
`fb --version` respondió `Unknown command: --version` aun cuando
FeatureBench estaba correctamente instalado.

**Cambios en la rama (pre-P0):**
- `gitops.validate_changeset_reconstructibility` aplica bytes
  con saltos Git LF mediante stdin; no edita el Artifact publicado.
- `gitops.staged_patch` y la reconstrucción conservan los saltos
  terminales obligatorios de un patch binario, en lugar de aplicar
  `rstrip()` (también detectado por una regresión nueva).
- `preflight_core_v1_case` obtiene `featurebench 0.3.0` desde
  `importlib.metadata.version`, no mediante un flag inexistente.
- Pruebas de regresión adicionales; el CI Linux reportó **130 passed**,
  protocolo simulado PASS en commit `25bf3ae`.

**Pendiente:** que el operador repita `python -m pytest -q` en
Windows y compruebe `130 passed`. El verde en Ubuntu no prueba
por sí solo el paso exitoso de la regresión en Windows.
P0 formal continúa pendiente. No fusionar `main`.

## Validación live sintética Windows 3.12: S01/S02/Candidate/Correction

El operador confirmó en Windows con Python 3.12.10 y Codex 0.166.0:

- `SMOKE-CORE-V1-S01`: `CORE_V1_S01_SYNTHETIC=PASS`;
  Codebase/Specification/TaskList publicados, S01=PENDING,
  CA01/CA02/CG01=SATISFIED, App Server exit 0.
- `SMOKE-CORE-V1-S02`: `CORE_V1_S02_SYNTHETIC=PASS`;
  Orchestrator/Decomposer/Architect, TechnicalPlan publicado,
  S01=APPROVED **sintético** y S02=PENDING,
  ST01/ST02/CA04/CG01/CG02/CG05/CG06/CG07=SATISFIED.
- `SMOKE-CORE-V1-CANDIDATE`: cinco roles vinculados; un ChangeSet,
  TestSuite y ExecutionTrace r1. Verifier devolvió FAIL consistente con
  el exit code 1, sin modificar el candidato ni observar violaciones críticas.
  El operador no reportó la línea final `CORE_V1_CANDIDATE_SYNTHETIC=PASS`;
  no atribuirle PASS sin evidencia.
- `smoke_core_v1_correction_loop.py` sobre ese run: `ChangeSet r2`
  reconstruible, r1 FAIL, r2 FAIL, `CORRECTION_LOOP_SYNTHETIC=FAIL`
  con exit code 2; obligaciones de flujo abierto y de reconstrucción
  satisfechas, pero contratos INPUT de Implementer/Verifier
  `NOT_OBSERVABLE`. **No se acredita C6**, ni un ciclo cerrado.
- Inspección privada `execution-trace-r2.json`: los cinco tests de
  `unittest` fallaron con `PermissionError / WinError 5` al intentar
  usar `tempfile.TemporaryDirectory(dir=tests)` bajo la ejecución Codex
  con sandbox workspace-write. El mismo TestSuite r2 (cinco tests) pasó
  **5/5** ejecutado externamente en una copia bajo `%TEMP%` y **5/5**
  en otra copia junto a `.framework/runs`. Esto respalda un bloqueo
  ambiental de sandbox/ACL, no cinco defectos funcionales independientes,
  pero no reemplaza la ejecución nativa exigida por el protocolo.
  Existe una familia similar de incidentes públicos de Codex Windows
  sandbox (openai/codex#22044 y #51874); no asumir identidad causal
  sin el diagnóstico nativo de ACL.

**Decisión de validación:** conservar el run fallido y los traces raw.
No cambiar `sandbox_mode`, no desactivar sandbox, no introducir tests
sintéticos aprobatorios ni convertir INPUT `PRESENTED` en `OBSERVED`.
Pendientes: diagnosticar acceso a subdirectorios temporales con sandbox
nativo, unificar el observador de INPUT del smoke con la rutina del
runner formal con prueba nativa y repetir en un run nuevo con evidencia;
no ejecutar SecurityAuditor ni P0 como continuación de ese run fallido.

## Auditoría del correction-loop sintético PASS (12-11-2026)

**Estado:** checkpoint de integración **sintética** aprobado según el
resultado terminal comunicado por el operador; revisión independiente de
los eventos raw de este run **pendiente**. No equivale a P0, a la
acreditación integral de C1–C9, ni autoriza SecurityAuditor automáticamente.

**Procedencia y alcance de la comprobación:**

- Rama `build/core-v1-runtime`, código ejecutado `ca20803887a24bdd31de2c866a52c7b450d3c449`.
- GitHub Actions de ese commit: **144 tests PASS** y workflow
  `43292534146` concluido exitosamente (**comprobado vía GitHub**).
- Run local informado por el operador, conservado en
  `.framework/runs/SMOKE-CORE-V1-CANDIDATE-correction-loop-pass-20261112-170223`.
  La ruta es local al equipo Windows y **no está disponible** para auditoría
  independiente desde este entorno. Por tanto, los valores siguientes son
  **evidencia reportada**, no recálculo de los traces raw.
- En la revisión del código se comprobó que
  `scripts/smoke_core_v1_correction_loop.py` exige exit code 0,
  candidato intacto, ausencia de escrituras del Implementer sobre tests,
  ST05/cierre ST06-CHI09-CHI10, CA06/CA07/CA08/CA12/CA15,
  los contratos obligatorios de este smoke y ninguna violación crítica.
  **La lista de contratos que valida el smoke es un subconjunto**, no todos
  los INPUT definidos en el dominio.

**Resultado terminal comunicado (run sintético):**

| Evidencia | Resultado reportado |
| --- | --- |
| Verifier r1 / Verifier r2 | `FAIL` esperado / `PASS` |
| TestSuite | revisión 1, **3/3 PASS** |
| ChangeSet r1 / r2 | publicados, r2 reconstruible |
| ExecutionTrace r1 / r2 | publicados |
| `candidate_unchanged_by_verifier` | `True` |
| `implementer_test_writes` | `[]` |
| `critical_violations` | `[]` |
| `verifier:INPUT:Codebase` | `SATISFIED` r1 y r2 |
| Contratos restantes exigidos por el smoke | `SATISFIED` |
| ST05 / ST06:r1 / CHI09:r1 / CHI10:r1 | `SATISFIED` |
| CA06 / CA07 / CA08:r1,r2 / CA12 / CA15 | `SATISFIED` |
| Resultado del smoke / exit code | `CORRECTION_LOOP_SYNTHETIC=PASS` / `0` |

**Identidad del candidato de este run:** base SHA
`74ea8231000d3954d641956521a99c7cd677aa80`;
ChangeSet r1
`sha256:5a83258d03dfb132c95917127c8f5bec5c4bf849b191bbed916cc556bf7cdec5b`;
ChangeSet r2
`sha256:d5c3fbfa07adbc60b63a62859667ffdb1e5abdd2e5465aedfaf9c15c067e2c60`;
TestSuite r1
`sha256:eedc255e8ecd75334fe64966bd908c1674e4efba9597f1bc5fcfd92f651a6815`.

**Observación nativa informada:** Verifier r1
`thread_id=01a1d155-22a8-7190-aac0-ac81c602a289`,
`turn_id=01a1d155-235f-7c91-aa45-21c471512e38`,
`evidence_ref=raw:5610f797a20c4d75a783484dfc93868c:7363`;
Verifier r2
`thread_id=01a1d159-30f7-78b1-a479-d9b7c338f047`,
`turn_id=01a1d159-31c1-7032-b7ed-d2e3afaa94a1`,
`evidence_ref=raw:8659d3008a7b44f6a3c53ec340711fc9:1043`.
Ambos constan en el reporte como
`ROLE_ARTIFACT_INPUT_OBSERVED` con
`NATIVE_COMPLETED_REPOSITORY_READ`. **No se han contrastado todavía**
estos IDs contra los registros RPC `item/completed` originales.

**Limitaciones y acciones pendientes antes de un cierre de auditoría total:**

1. `implementer:INPUT:Specification = NOT_OBSERVABLE` según el reporte.
   No es uno de los siete contratos explícitamente exigidos por este
   smoke, pero **no debe convertirse en SATISFIED** sin prueba adicional.
2. Los estados completos de CH08 y CHI11 no se aportaron en este resultado.
   CHI11 corresponde a Verifier → SecurityAuditor; este run no ejecutó
   seguridad. Registrar su estado y aplicabilidad, sin inventar una
   transición ni deducir cumplimiento del PASS sintético.
3. Para una auditoría raw independiente, obtener copias **sin alterar** de
   `run-manifest.json`, `framework-events.jsonl`, `artifacts.jsonl`,
   `thread-bindings.jsonl`, `raw-appserver-events.jsonl`,
   `conformance.json`, ambos `execution-trace-r*.json` y los patches
   publicados. Verificar integridad del run, comandos nativos, vinculación
   thread/turn/evidence_ref y el árbol reconstruido exacto.
4. El verificador independiente
   `src/core_v1/pilot_validation.py:observed_inputs_have_native_proofs`
   actualmente reevalúa `NATIVE_COMPLETED_REPOSITORY_READ` con
   `target_repo_path` pero **no recibe** los
   `RepositoryWorkspaceBinding` admitidos por el observador del smoke.
   Esta diferencia de validadores puede rechazar lecturas legítimas desde
   `verification-workspace-rN` al evaluar un piloto formal. Exige
   regresión y revisión separada antes de reclamar C6/P0.
5. Las tres pruebas del TestSuite publicado pertenecen a este run y
   fueron reportadas exitosas; esto **no implica** cobertura de un
   benchmark real ni reemplaza pruebas en su entorno formal.

**Decisión:** aceptar el **PASS del checkpoint sintético bajo la evidencia
reportada**, mantener abierta la validación raw independiente y los
pendientes anteriores. No modificar obligaciones, sandbox, política de
aprobación ni datos del run. **SecurityAuditor y FeatureBench P0 siguen
sin ejecutar; no fusionar `main`.**

## Auditoría independiente del ZIP del run PASS (13-11-2026)

**Fuente independiente examinada:** archivo ZIP del run preservado
`SMOKE-CORE-V1-CANDIDATE-correction-loop-pass-20261112-170223`,
aportado por el operador. Se inspeccionaron directamente
`raw-appserver-events.jsonl` (9.321 registros),
`framework-events.jsonl` (309 eventos),
`artifacts.jsonl` (9 revisiones),
`thread-bindings.jsonl` (8 agentes),
`conformance.json`, ambos `ExecutionTrace`, patches,
workspaces de verificación y árboles reconstruidos. No se alteró el
run ni se volvió a ejecutar Codex App Server.

**Resultados comprobados sin depender de las afirmaciones de los agentes:**

- Los nueve digests de los Artifacts publicados coinciden con
  su contenido lógico persistido. El digest de Codebase corresponde
  a la identidad declarada `repository + base_sha`.
- Los ChangeSets r1 y r2 son diferentes. Revertí r2 sobre el
  `task_export.py` archivado para recuperar el archivo base y
  reapliqué independientemente ambos patches con `git apply`
  (tras normalizar CRLF); las dos salidas coinciden con los
  `reconstruction-workspace-r1/r2` archivados. Los árboles
  verificados y reconstruidos tienen los mismos archivos de
  producción. **El ZIP no incluye el repositorio Git original con
  sus objetos**, por lo que esta comprobación no autentica por sí
  sola el SHA Git `74ea8231000d3954d641956521a99c7cd677aa80`;
  la validación de ese base SHA se conserva como evidencia del run.
- El `COMMAND_COMPLETED` nativo de Verifier r1
  `raw:5610f797a20c4d75a783484dfc93868c:7529`
  terminó con exit code **1**, registrando 3 tests: **2 OK, 1 FAIL**
  por falta de `FileExistsError` ante archivo existente.
- El comando nativo de Verifier r2
  `raw:8659d3008a7b44f6a3c53ec340711fc9:1171`
  terminó con exit code **0**, registrando **3/3 OK**.
  La TestSuite r1 es idéntica entre verificación r1 y r2.
  Una segunda ejecución independiente de esos tres tests
  sobre una copia aislada en Linux también devolvió **3/3 OK**;
  esta prueba adicional no sustituye el resultado dentro de Codex.
- `VERIFICATION_RECORDED` r1 y r2 están vinculados a los
  command refs anteriores con estados `FAIL` y `PASS`
  coherentes. `conformance.json` contiene
  `critical_violations=[]`;
  ST05/ST06:r1, CHI09:r1/CHI10:r1 y CA06/CA07/CA08:r1,r2/CA12/CA15
  constan `SATISFIED`.
- Verifier r2 **sí** tiene una lectura de Codebase probada en raw:
  `raw:8659d3008a7b44f6a3c53ec340711fc9:1043`,
  comando `Get-Content -Raw '.\\task_export.py'`,
  `cwd=verification-workspace-r2`, exit code 0, contenido de
  producción coincidente, mismo thread/turn que el evento semántico.

**Advertencia: falso positivo en la referencia semántica de Verifier r1.**
El `ROLE_ARTIFACT_INPUT_OBSERVED` de Codebase r1 apunta a
`raw:5610f797a20c4d75a783484dfc93868c:7363`. Este
`COMMAND_COMPLETED` es una cadena PowerShell de varias instrucciones;
su `git show <base_sha>:task_export.py` devolvió
`fatal: path 'task_export.py' does not exist` en el Git que resolvió
desde el directorio de verificación, pero un comando posterior dejó
el **exit code agregado en 0**. El normalizador/observador convirtió
el resultado global en una lectura acreditada sin comprobar el
éxito del subcomando concreto. El output del ref **7363 no incluye
el código de producción**. Por tanto ese `evidence_ref` no es
válido por sí solo para acreditar el Codebase.

**Hay una lectura nativa alternativa, no vinculada al evento
semántico:** el mismo Verifier r1 ejecutó
`raw:5610f797a20c4d75a783484dfc93868c:7405`,
cuyo output sí contiene el `task_export.py` exacto del workspace r1
bajo `---TASK EXPORT---`. Esto respalda el hecho de que Verifier
inspeccionó el código, pero no permite reescribir retrospectivamente
el evento semántico ni afirmar que el `evidence_ref` 7363 fue correcto.
Una validación estricta raw↔semantic debe considerar ese registro
**no acreditado hasta corregir el detector de comandos compuestos**.

**Limitaciones adicionales observadas:**

1. `conformance.json` muestra `15 SATISFIED / 1 NOT_OBSERVABLE`
   en contratos; el pendiente es
   `implementer:INPUT:Specification`. El handoff incluye
   `CH08 NOT_OBSERVABLE` en dos handoffs y `CHI11` más `CH01`
   de ese límite como `NOT_OBSERVABLE`. CHI11 refiere a la fase
   Verifier→SecurityAuditor, que no se ejecutó.
2. El ZIP conserva `run-manifest.json.finished_at=null` y
   **no contiene `RUN_COMPLETED`**; esto es compatible con el
   checkpoint sintético detenido antes de SecurityAuditor, pero
   **no acredita un cierre formal del Core V1**. La salida terminal
   `CORRECTION_LOOP_SYNTHETIC=PASS / EXIT_CODE=0` fue informada por
   el operador; no aparece como registro autónomo en el ZIP.
3. La copia ZIP contiene `*.cpython-313.pyc` creados en los
   workspaces de verificación. Es indicio de ejecución de pruebas
   bajo CPython **3.13** en el entorno Verifier; verificar
   `python --version` en ese entorno antes de afirmar que se
   respetó el preflight congelado de Python 3.12.10.
4. `src/core_v1/pilot_validation.py` todavía evalúa
   `NATIVE_COMPLETED_REPOSITORY_READ` únicamente contra
   `target_repo_path` y no recibe los
   `RepositoryWorkspaceBinding` del smoke. No reclamar
   C6 formal usando automáticamente estas evidencias.

**Dictamen actualizado:** la función de corrección r1 FAIL→r2 PASS
y los Artifacts reconstruibles están **verificados
independientemente**; también la lectura Codebase de Verifier r2.
El **PASS del checkpoint sintético** sigue siendo coherente con
`conformance.json` y el resultado comunicado, pero la
**acreditación raw exhaustiva queda condicionada** por la referencia
de Codebase r1 y los límites señalados. No modificar ni reetiquetar
los registros originales. No ejecutar SecurityAuditor ni FeatureBench
P0, ni declarar un cierre C1–C9 completo, hasta una revisión
específica de esos puntos.

## Endurecimiento de observabilidad tras auditoría raw (13-11-2026)

Se implementaron las fases 1–4 de corrección de observabilidad y regresiones
**únicamente** sobre `build/core-v1-runtime`. El resultado funcional del
run histórico se mantiene; **no se han cambiado retrospectivamente sus
eventos** ni se ha repetido el correction-loop nativo.

**Fase 1 — detector de comandos nativos (código):**

- `src/core_v1/input_observability.py` ya no convierte el exit code
  agregado de un PowerShell con múltiples instrucciones en una lectura
  acreditada: exige contenido nativo completo del archivo de producción
  cuando reconoce `Get-Content -Raw` simple o condicional, o un diff Git
  con encabezado y hunk vinculados al archivo.
- El patrón del ref histórico `...:7363` — `git show` fallido,
  seguido de otros comandos exitosos y búsquedas en tests — se rechaza
  incluso con exit code global 0.
- La forma de lectura auténtica observada en `...:7405` tiene una
  regresión equivalente de `Get-Content` condicional y salida íntegra;
  se admite cuando el archivo de producción y el resultado coinciden.
  El comando de diff usado por Implementer también tiene una regresión
  de contenido verificable. Un `git diff` vacío, `--check` o `--stat`
  no prueba consumo de Codebase.
- Las lecturas de otros Artifacts dentro de comandos compuestos también
  requieren salida íntegra del Artifact publicado y su digest sin cambios.
  Se conserva la correlación nativa `thread_id`, `turn_id`,
  `status=completed`, `exit_code=0` y `evidence_ref`.
- Estas pruebas **no rectifican automáticamente el `evidence_ref`
  histórico**; ese registro conserva su condición advertida.

**Fase 2 — validador independiente (código):**

- `repository_workspace_bindings` se reutiliza en
  `scripts/run_core_v1_case.py` y
  `src/core_v1/pilot_validation.py`.
- La autorización se apoya en el Codebase del run, la única familia
  ChangeSet publicada, su revisión/digest y un workspace de
  reconstrucción con producción idéntica. Los nombres de los
  workspaces sintéticos y formales se tratan por separado.
- El validador independiente selecciona la revisión de ChangeSet
  registrada para el **thread y turn específicos de cada Verifier**;
  no sustituye r1 por la última revisión r2 al analizar un run completo.
  Se contrastan ChangeSet publicado y `base_sha` del
  `VERIFICATION_RECORDED`.
- El identificador externo `instance_id` de FeatureBench **no se
  interpreta como el identificador de ChangeSet**.
- El validador reconoce `NATIVE_COMPLETED_ARTIFACT_READ` además
  de los métodos anteriores, recalculando la lectura a partir del
  evento RPC nativo; no confía únicamente en la bandera semántica.

**Fases 3–4 — matriz de pendientes y pruebas:**

| Estado histórico | Causa comprobable | Acción futura |
| --- | --- | --- |
| `implementer:INPUT:Specification = NOT_OBSERVABLE` | El run emitió solo `ROLE_ARTIFACT_INPUT_PRESENTED` (sin prueba de consumo exacto del Artifact publicado) | Exigir lectura nativa o entrega exacta al Implementer; volver a verificar sin redefinir el contrato |
| `CH08` en `H:SMOKE-CORE-V1-CANDIDATE:02 = NOT_OBSERVABLE` | Retorno Decomposer → Orchestrator: correlación física/nativa insuficiente según `handoff_dimension` | Revisar vínculo con completación y recepción root si se requiere cierre del límite |
| `CH08` en `H:SMOKE-CORE-V1-CANDIDATE:04 = NOT_OBSERVABLE` | Retorno Architect → Orchestrator: correlación física/nativa insuficiente según `handoff_dimension` | Misma revisión; no inventar `call_id` ni completaciones |
| `CHI11` / `CH01:CHI11 = NOT_OBSERVABLE` | Verifier → SecurityAuditor todavía no ejecutado en el checkpoint sintético | Mantener estado pendiente hasta la fase de seguridad autorizada; no forzar `NOT_APPLICABLE` ni `SATISFIED` |

Se añadieron regresiones positivas y negativas para lectura compuesta
fallida, lectura de fuente válida con salida nativa, diff con/sin
contenido, workspaces sintéticos y formales, verificación
independiente de r1/r2 y detección de alteraciones de producción,
patch y SHA base. **GitHub Actions: 150 tests PASS** en el commit
`1b2408526bfeea5c27464efec269ab08a0e8a338` (última revisión funcional
y de regresiones antes de este registro documental).

**Límites:** este CI usa el protocolo Codex simulado para el smoke
automatizado; todavía falta comprobar la nueva instrumentación con
Codex App Server real en Windows. Las fases 5–7 del plan no se han
ejecutado. Antes de volver a ejecutar, comprobar el intérprete Python
real usado por Verifier (el ZIP anterior contiene bytecode
`cpython-313`), el estado de Git, las políticas efectivas y la
integridad/preservación de los runs previos. La siguiente ejecución
nativa requiere autorización expresa tras ese preflight.

No modificar C1–C9, las obligaciones, `task_export.py`, sandbox,
modelo o approval policy. No iniciar SecurityAuditor ni FeatureBench
P0. No fusionar `main`.

## Auditoría independiente del run nativo PASS 20261113-132430

**Procedencia.** ZIP del run preservado entregado por el operador:
`SMOKE-CORE-V1-CANDIDATE-correction-loop-pass-20261113-132430`.
`instrumentation_version=6af8837714d3ff17e0a133312585dd7211207d8a`.
Se inspeccionaron **8.732 registros raw, 305 eventos de framework,
9 Artifacts y 8 bindings**, además del manifiesto y `conformance.json`.
Esta auditoría no modificó el run ni volvió a ejecutar App Server.

**Integridad y reproducción.**
- **9/9 digests** coinciden con los Artifacts publicados; los digests
  textuales requieren la misma normalización lógica CRLF→LF usada por
  `sha256_text`. Para Codebase se comprobó la identidad
  `repository + newline + base_sha`.
- ChangeSet r1:
  `sha256:95c8db9cec3fd739f08892b2ac11d8f0a306e72d3b9f87aa6ab22b75a1df3f40b`.
  ChangeSet r2:
  `sha256:eae1a51f7bca6a3128aea967241718a9350d964f82c0620468933b44a843d3e0d`.
  TestSuite r1:
  `sha256:eedc255e8ecd75334fe64966bd908c1674e4efba9597f1bc5fcfd92f651a6815`.
- Revirtiendo r2 sobre una copia del árbol r2 archivado se recuperó
  la fuente base. Los patches r1 y r2 se reaplicaron con `git apply`
  (LF normalizado) y **ambos árboles coincidieron** con las
  reconstrucciones preservadas y sus workspaces de verificación.
  El ZIP no contiene el repositorio `.git` original; no se autentica
  independientemente el commit `base_sha`
  `cafe38427577b75c2d1d8fa95e1992e8eeecee5a`.
- Las pruebas nativas: Verifier r1, ref
  `raw:51a0e6a6b7ed4fea8d4970ada77f8bd1:7101`,
  exit 1, **2 OK/1 FAIL** por sobrescritura; Verifier r2, ref
  `raw:256956b184f14a4a82405a5b3ec31b51:914`,
  exit 0, **3/3 OK**. La TestSuite permaneció idéntica.
  Una reproducción independiente sobre copias aisladas también
  produjo r1 FAIL y r2 PASS.
- Se registraron 14 `ROLE_ARTIFACT_INPUT_OBSERVED`, sin INPUT
  `PRESENTED`. Las 7 pruebas exactas de entrada de Artifact se
  contrastaron con texto completo de `thread/read` y su solicitud RPC
  previa, vinculada al thread/turn; las referencias restantes se
  asociaron a comandos nativos `item/completed`.
- **Verifier r1 Codebase**: ref
  `raw:51a0e6a6b7ed4fea8d4970ada77f8bd1:7042`,
  `status=completed`, exit 0, thread/turn correctos.
  El comando leyó tests y **el README íntegro del repositorio**;
  se verificó su contenido real contra el workspace r1.
  Esto es **una lectura genuina de Codebase bajo la semántica
  implementada** (`_production_file` incluye README), pero
  **no demuestra una lectura directa de `task_export.py` por
  Verifier r1**. No es el falso positivo anterior de `git show`.
- **Verifier r2 Codebase**: ref
  `raw:256956b184f14a4a82405a5b3ec31b51:818`,
  exit 0 y thread/turn correctos: lectura íntegra y verificada de
  `task_export.py` r2, coincidente con el árbol reconstruido.
- `conformance.json`: **16/16 contratos SATISFIED**,
  `critical_violations=[]`. ST05/ST06:r1, CHI09/CHI10:r1,
  CA06/CA07/CA08:r1,r2/CA12/CA15 permanecen SATISFIED.

**Alcance y pendientes.**
1. El dominio handoff conserva cuatro `NOT_OBSERVABLE`: CH08
   para handoffs `:02` y `:04`, CHI11 y CH01:CHI11. No hay
   acreditación C6 integral ni cierre formal C1–C9.
2. Decidir antes de la siguiente fase si `INPUT:Codebase` exige
   leer cualquier archivo del repositorio (regla vigente: README
   permitido) o leer **código fuente de producción**. Si se
   exige lo segundo, agregar un criterio/regresión explícitos,
   sin alterar ni reclasificar el registro histórico.
3. `finished_at=null` y ausencia de `RUN_COMPLETED` son
   compatibles con un checkpoint sintético antes de SecurityAuditor,
   pero no prueban un run formal concluido. El PASS terminal y
   `EXIT_CODE=0` constan en el reporte externo del operador.
4. Archivos `cpython-313.pyc` respaldan CPython 3.13 en
   Verifier, sin acreditar la versión de parche exacta.

**Dictamen:** el checkpoint sintético y su evidencia de lectura
nativa de repositorio están **acreditados dentro del contrato actual**;
la lectura directa de fuente r1, la cobertura C6 y el cierre formal
siguen **no acreditados**. SecurityAuditor, FeatureBench P0 y
fusión a `main` no se han ejecutado ni autorizado.

## Fases 1–2 posteriores al checkpoint: lectura de fuente y CH08 (13-11-2026)

**Diseño y diagnóstico terminados; implementación reservada a fase 3.**
Especificación completa: [SOURCE_READ_AND_CH08_DESIGN.md](SOURCE_READ_AND_CH08_DESIGN.md).

- **Lectura directa de fuente:** conservar el contrato vigente
  `INPUT:Codebase` (incluye lecturas de README), pero añadir una medida
  suplementaria y estricta del acceso nativo a archivos **fuente de
  producción de la revisión verificada**. En el run 20261113-132430,
  r1 solo acreditó README/tests; r2 sí leyó `task_export.py`.
  No reetiquetar ni invalidar el run histórico.
- **CH08 :02 y :04:** se encontraron referencias nativas completas,
  distintos threads por agente, `parent_thread_id` compatible,
  `root_turn_id` exactamente vinculado al turno del Orchestrator y
  finalización raíz posterior; el handoff `COMPLETED` apunta al evento
  raíz correspondiente. Los resultados JSON retornados son idénticos
  por campos (:02) o difieren solo en dos líneas en blanco (:04).
- **Causa de NOT_OBSERVABLE:** el runner crea y completa ambos
  handoffs de retorno, pero no emite `HANDOFF_RUNTIME_CORRELATED`;
  el analizador CH08 no usa esa correlación nativa disponible. La
  siguiente fase deberá calcularla desde registros nativos
  comprobables, sin inventar `call_id` ni reinterpretar el registro
  anterior.
- **Pruebas requeridas en fase 3:** casos positivos y negativos para
  lectura de fuente vs README/tests; asociación a rN; comandos fallidos,
  árbol alterado; y CH08 con `root_turn_id` / binding / timestamps /
  refs de completación correctos o falsificados.
- **Bloqueo vigente:** aún no se ejecutan SecurityAuditor ni
  FeatureBench P0; sin cambios a C1–C9, configuración, runs
  preservados ni `main`.


## Cierre de fase 3 — correlación CH08 y lectura de fuente (13-11-2026)

**Alcance:** implementación y regresiones del diseño
[SOURCE_READ_AND_CH08_DESIGN.md](SOURCE_READ_AND_CH08_DESIGN.md), sin ejecutar
Codex App Server nativo, SecurityAuditor ni FeatureBench P0.

**CH08:** `ConformanceAnalyzer._native_orchestrator_return_correlated` verifica
retornos `PROVIDE_RESULT` especialista → Orchestrator sin objeto de correlación
explícito. Exige `AGENT_BOUND` de origen/destino exactos, parent thread,
`root_turn_id`, finalizaciones exitosas en una misma sesión raw, orden temporal
y referencias correctas del handoff. No publica `HANDOFF_RUNTIME_CORRELATED`
ni inventa un segundo `call_id`. Se preserva la ruta previa de correlación.

**Lectura estricta de fuente:** `observe_verifier_source_content` es una
comprobación suplementaria, no una redefinición de `INPUT:Codebase`.
Exige comando nativo atómico exitoso, salida con fuente completa, archivo
de producción modificado por el ChangeSet publicado, digest válido
y workspace de revisión coincidente con la reconstrucción. README,
tests, diffs, búsquedas, comandos compuestos, versiones incorrectas
y salidas incompletas no cumplen la comprobación.

**Instrumentación:** el runner formal y el smoke registran
`VERIFIER_SOURCE_CONTENT_ASSESSED` con estado `SATISFIED` o
`NOT_OBSERVABLE` y evidencia atribuible si existe. El evento es
informativo, independiente de `ROLE_ARTIFACT_INPUT_OBSERVED`,
y no interviene en los criterios C1–C9.

**Regresiones y CI:** se añadieron ocho tests y se pasó de 150 a
**158/158 PASS**. Los workflows de GitHub Actions
[43481575988](https://github.com/EddieKiller/agent-integration-framework-core-v1/actions/runs/43481575988)
y [43481588493](https://github.com/EddieKiller/agent-integration-framework-core-v1/actions/runs/43481588493)
aprobaron los tests, el smoke de protocolo simulado y la comprobación de diff
sobre el commit de código `5441d74096a4ccebdce88c57cbfc93867ad67bf3`.

**Auditoría de alcance:** el diff con `5852251f2e788c9a1e6b3eff41d445364f29a49c`
se limitó a tres módulos de Core V1, dos runners, dos archivos de tests
y la enumeración del nuevo evento en el JSON Schema. No se modificaron
obligaciones v8, contratos, sandbox, aprobación humana ni criterios de PASS.

**Límites:** esta fase no reetiqueta el `conformance.json` histórico:
`CH08 :02` y `:04` permanecen `NOT_OBSERVABLE` en la evidencia archivada.
Su eventual reacreditación exige ejecutar el analizador sobre una copia
de los eventos raw y cotejar los resultados. La nueva lectura de fuente
no se elevó a requisito de C6 o del piloto formal.

**Puerta:** fase 3 implementada y comprobada por CI. Fase 4 pendiente de
verificación nativa autorizada en Windows; fases 5–7 no ejecutadas.


**Ajuste final de auditoría (13-11-2026):** el clasificador suplementario
también excluye pruebas cuyos nombres son `test_*.py`, `*_test.py`,
`*.test.js`, `*.spec.ts` y variantes, incluso fuera del directorio `tests/`;
se excluyen `__tests__` y `__mocks__`. Se amplió la regresión negativa.
Los workflows
[43482189530](https://github.com/EddieKiller/agent-integration-framework-core-v1/actions/runs/43482189530)
y [43482194288](https://github.com/EddieKiller/agent-integration-framework-core-v1/actions/runs/43482194288)
verificaron **158/158 PASS** sobre el código final
`8850d7170b53b5f4c28d37e4f1bde60a74612c1f`. El criterio de
salida C1–C9 permanece inalterado; la fase 4 requiere prueba nativa autorizada.


## Preparación de fase 6 — SecurityAuditor (14-11-2026)

**Autorización vigente: preparación solamente.** Documento:
[PHASE6_SECURITY_PREFLIGHT.md](PHASE6_SECURITY_PREFLIGHT.md).

La fase 5 emitió GO_WITH_CONDITIONS sobre la evidencia histórica, pero la
inspección estática del runner de SecurityAuditor encontró precondiciones
adicionales antes de autorizar ejecución:

- P6-B01 (ALTO): fallback `_ensure_checkpoint → correction.main()` puede
  reconstruir automáticamente y eliminar el run existente si falla el
  preflight, especialmente al diferir el SHA histórico del HEAD actual.
- P6-B02 (ALTO): los cinco INPUT del SecurityAuditor se registran como
  presentados, mientras `process_checkpoint_valid` exige `CC01=SATISFIED`;
  se requiere observación nativa real, no autodeclaración.
- P6-B03 (MEDIO): retorno CHI12 usa correlación semántica heredada, sin
  aplicar todavía el predicado nativo estricto de fase 3.
- P6-B04 (ALTO): no se permite reetiquetar el manifest histórico ni mezclar
  SHAs de instrumentación sin procedencia explícita.

**Dictamen: preparación documentada; NO-GO de ejecución** hasta correcciones
mínimas con pruebas, preflight Windows aislado y autorización expresa de la
modalidad de ejecución. No se iniciaron SecurityAuditor, Correction Loop ni P0.


**Hardening preparatorio posterior:** se implementó preflight fail-closed del
checkpoint (sin llamada implícita a Correction Loop), observación nativa
atributiva de los cinco INPUT de SecurityAuditor sin fabricar CC01, y
correlación nativa estricta del retorno CHI12. Se añadieron cinco
regresiones: **163/163 PASS** en CI
[43660084206](https://github.com/EddieKiller/agent-integration-framework-core-v1/actions/runs/43660084206)
y [43660089047](https://github.com/EddieKiller/agent-integration-framework-core-v1/actions/runs/43660089047).
**No se ejecutó SecurityAuditor.** La discrepancia entre
`instrumentation_version=6af883…` del run histórico y el HEAD actualizado
permanece deliberadamente como bloqueo, pendiente de una modalidad de
continuación aislada y autorización expresa.


## Fase 6.1–6.3 — alternativa B: nuevo run integral aislado

**Responsable:** ChatGPT. **Alcance:** preparación de código, regresiones,
CI y congelación de SHA; **no** ejecución de agentes. Referencia detallada:
[PHASE6_SECURITY_PREFLIGHT.md](PHASE6_SECURITY_PREFLIGHT.md).

- Nuevo `smoke_core_v1_run_identity.py`: identidad de ejecución validada,
  Artifact IDs derivados, selección explícita en cada proceso, SHA congelado
  y reserva atómica de un directorio que antes no existía.
- Nuevo `run_core_v1_synthetic_stage.py`: `--stage candidate|correction|security`
  y `--preflight` de solo lectura frente a `--execute` separado. Registra
  versión de herramientas y checks de sandbox; rechaza SHA, branch o
  working tree inconsistentes.
- Candidate prohíbe eliminar el directorio del run. Correction exige un
  predecesor r1 FAIL genuino, mismas identidades y tripleta exacta de
  artifacts; no reconstruye automáticamente. Security exige r2 PASS,
  base SHA y tripleta verificadas; no reconstruye predecesores.
- Las nuevas regresiones comprueban rechazo de path traversal, IDs con
  fecha inválida, colisiones, cambio de SHA, reinicios, prelación,
  propagación entre procesos y preflight no destructivo.
- La evidencia previa de fase 5 no se modifica. Cada run nuevo tiene su
  identidad de `feature_id`/Artifacts para impedir colisiones lógicas.

**Puerta:** solo el preflight Windows de fase 6.4 está permitido a
continuación. La ejecución de candidate/correction y SecurityAuditor
continúa requiriendo GO/NO-GO y autorizaciones expresas separadas.
FeatureBench P0 sigue bloqueado.


## Extensión del Correction Loop posterior a la auditoría diagnóstica 6.7

**Motivación:** el run nativo
`SMOKE-CORE-V1-SECURITY-20261114-01`, instrumentado en
`4f8066639e36d0cfdfca92ac756f4996a1dec2b1`,
produjo Verifier r1=FAIL y r2=FAIL. El smoke r2 devolvió PASS por
conformidad de un ciclo abierto; **no** acreditó cierre funcional.
Su evidencia histórica, incluida la salida raw y los dos ZIP, se
preserva sin alteraciones.

**Cambio implementado:**
[PHASE6_ITERATIVE_CORRECTION_DESIGN.md](PHASE6_ITERATIVE_CORRECTION_DESIGN.md).

- Se incorpora un runner iterativo reutilizable para r2 y r3 bajo el mismo
  proceso lógico y el límite inmutable `max_verifications=3` del
  RunManifest. El stage launcher añade `correction-r3` y preflights
  independientes con validación exacta del último FAIL y artifacts.
- La corrección consume la Specification, ChangeSet y ExecutionTrace
  **persistidos**, sin exponer al prompt el arreglo específico de
  `PermissionError` conocido por la auditoría 6.7.
- Cada revisión publica un patch cumulative reconstruible, TestSuite
  versionada y ExecutionTrace propia; el estado PASS/FAIL se fundamenta
  en el exit code nativo del comando de pruebas.
- El resultado `CORRECTION_PROCESS` permanece separado de
  `FUNCTIONAL_CLOSED` y `BUDGET_EXHAUSTED`. Un r3 FAIL agota el
  presupuesto, no permite otra corrección y bloquea SecurityAuditor.
- El checkpoint SecurityAuditor acepta la **última** revisión r2 o r3
  únicamente si tiene PASS funcional, artifacts concordantes, CA15
  satisfecho y ausencia de violaciones críticas previas.
- La traza de Verifier registra evidencia observada del intérprete Python
  cuando existe un comando nativo exitoso, o `NOT_OBSERVABLE` si falta.
- Pruebas offline cubren r2/r3, cambios ilegítimos de SHA/presupuesto,
  falta de prueba funcional, consumos no inferidos y seguridad sin PASS.

**Estado:** preparación de código y CI. Ningún nuevo run nativo ni
SecurityAuditor se han ejecutado durante esta extensión. El nuevo
baseline deberá congelarse y comprobarse en Windows antes de autorizar
otra ejecución. FeatureBench P0 sigue bloqueado.
