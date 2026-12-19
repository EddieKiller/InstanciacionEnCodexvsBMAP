# Pilot P0 — runbook formal Core-V1

> **AVISO METODOLÓGICO (2026-11-18): RUNBOOK HISTÓRICO, NO AUTORIZADO
> PARA EJECUTAR P0 OBSERVACIONAL D21/D22/D26/D27.**
> El investigador [aprobó expresamente la enmienda D21/D22](../methodology/ENMIENDA_PREPILOT_METODO_CUALITATIVO_D22.md)
> para el futuro P0/E1–E3: coordinación nativa autónoma y auditoría
> cualitativa por obligación v8 sin C_d/E_d agregados.
> Los comandos, criterios C1–C9 y runner Python por etapas descritos **más
> abajo** corresponden a la variante histórica y **no se deben ejecutar
> como si implementaran la enmienda aprobada**. Se conservan para
> trazabilidad. La aprobación del método no acredita preparación técnica
> ni ejecución de P0. Consultar el
> [runbook de preparación P0 observacional](RUNBOOK_P0_OBSERVACIONAL.md).

## Propósito

Este runbook define la ejecución formal del Pilot técnico P0 sin sustituir el scaffolding Core-V1 por otro harness.

Flujo:

    FeatureBench V1.1 task descriptor sanitizado
            ↓
    Core-V1 Python control plane
            ↓
    codex CLI app-server
            ↓
    AGENTS.md + .codex/agents + Skills + contracts
            ↓
    Artifacts / Handoffs / Gates / runtime evidence
            ↓
    S07/S08 APPROVED
            ↓
    RUN_COMPLETED
            ↓
    prediction JSONL
            ↓
    FeatureBench 0.3.0 / fb eval

No se usa Codex VS Code para producir la evidencia formal y no se usa fb infer para generar la solución.

## P0 congelado

    label: P0
    instance_id: Netflix__metaflow.b390a8d4.test_stub_generator.7bf08c98.lv1
    repository: Netflix/metaflow
    base_sha: b390a8d4459fed4c5e13271a434f9d77e756164c
    dataset: FeatureBench V1.1
    split: full

## Smoke previo de INPUT operacional (CC01 / C6)

Antes de comenzar P0, ejecutar la prueba determinista de correlación
(es parte de CI):

    python scripts/smoke_core_v1_input_observability.py

En el mismo Windows con Codex CLI autenticado y versión 0.166.0,
ejecutar una prueba nativa **real**, distinta del Pilot:

    python scripts/smoke_core_v1_input_observability_live.py --run-id SMOKE-INPUT-JOIN-02 --check-sequential

Este smoke abre un Orchestrator y un Architect real, publica una
Specification sintética con contenido único y recupera el turno nativo
del subagente por `thread/read(includeTurns=true)`. Debe informar
`SURFACE=LIVE_CODEX_APP_SERVER` y `INPUT_STATE=OBSERVED` para
demostrar la capacidad de observar una entrada real.

Si el resultado es `INCONCLUSIVE`, inspeccionar los eventos raw de
ese Run y comprobar si Codex presentó sólo una síntesis del Artifact
al hijo o si la API no expuso el historial. **No** declarar ese
consumo como observado sin evidencia. La misma instrumentación
también puede observar lecturas del Codebase vía comandos nativos
de lectura terminados satisfactoriamente, atribuidos al child thread.

El smoke de fixtures de CI **no** sustituye al live; C6 continúa
exigiendo cero NOT_OBSERVABLE aplicables para la salida técnica
del Pilot. No modificar las métricas para ocultar incertidumbre.

## 0. Revalidar el HEAD antes del Pilot

Después de cualquier cambio pre-P0:

    git switch build/core-v1-runtime
    git pull --ff-only
    python -m pytest -q
    git diff --check
    git status --short

No iniciar P0 con tests fallidos o working tree sucio.

## 1. Preparar FeatureBench y Docker

La versión experimental congelada es FeatureBench CLI 0.3.0.

    python -m pip install "featurebench==0.3.0"
    python -c "from core_v1.featurebench import installed_featurebench_version; print(installed_featurebench_version())"
    docker info

El evaluator es externo al proceso Core-V1. La CLI de
FeatureBench 0.3.0 **no acepta** `fb --version`; el preflight obtiene
la versión de los metadatos del paquete Python instalado en el entorno
virtual. En Windows, ejecutar `codex.cmd --version` en PowerShell si
`codex` invoca un `codex.ps1` bloqueado por la política de scripts.
El replay de ChangeSet recibe patches Git con LF; la instrumentación
normaliza CRLF al aplicarlos, sin modificar el Artifact ni su digest.

## 2. Crear descriptor agent-visible

Obtener la fila oficial V1.1 correspondiente a P0 en una fase de staging externa al runtime del agente y guardarla temporalmente como JSON.

Sanitizarla:

    python scripts/sanitize_featurebench_task.py --input C:\ruta\p0-official-row.json --output evaluation\featurebench\p0-task.json --label P0 --dataset-version V1.1 --split full

El descriptor resultante sólo puede contener label, instance_id, repository, base_sha, problem_statement, dataset_version y split.

No pueden entrar al runtime gold_patch/patch de referencia, test_patch, FAIL_TO_PASS ni PASS_TO_PASS.

## 3. Materializar Codebase

Preparar un checkout independiente de Netflix/metaflow exactamente en:

    b390a8d4459fed4c5e13271a434f9d77e756164c

Antes de comenzar debe estar limpio.

## 4. Preflight

    python scripts/preflight_core_v1_p0.py --task evaluation\featurebench\p0-task.json --target-repo C:\ruta\metaflow-p0

Debe finalizar con status = PASS.

El preflight comprueba selección exacta P0, baseSHA exacto, ambos working trees limpios, versiones Codex/FeatureBench, Docker, modelo, reasoning, sandbox, network, approval policy y máximo un subagent concurrente.

### Interfaz de revisión humana (alternativa recomendada)

Después de que `s01`, `s02` o `security` produzca su Gate `PENDING`,
la forma más simple de interactuar es un único comando:

    python scripts/review_core_v1_gate.py --run-id P0-FEATUREBENCH

El comando detecta el Gate pendiente, muestra el identificador, revisión,
ruta física y digest de cada Artifact y permite `V` para ver su contenido.
El investigador decide explícitamente `[1] Aprobar`, `[2] Solicitar ajustes`,
`[3] Rechazar` o `[0] Salir`. Aprobación, rechazo y feedback requieren
confirmar escribiendo `APROBAR`, `RECHAZAR` o `FEEDBACK`. Ningún Gate se
aprueba automáticamente; salir no escribe eventos.

Al solicitar ajustes S01/S02, el mismo comando registra feedback y
ejecuta la revisión opcional nativa correspondiente, manteniendo el Gate
`PENDING`. Después se debe revisar el Artifact actualizado e invocar
nuevamente el comando para aprobar o rechazar.

Para S07/S08, la interfaz solicita además si es necesario cambiar código.
Con ese dato utiliza los scripts existentes de feedback y remediación,
incluyendo reverificación y reauditoría cuando corresponde. Un hallazgo
crítico sin mitigar o una observación de seguridad insuficiente bloquea
la opción de aprobación en esta interfaz.

Se preservan los comandos manuales de abajo para auditoría y recuperación.
No deben ejecutarse **además** de la interfaz interactiva para la misma
acción humana: cada decisión o feedback debe registrarse exactamente una vez.
Si un subproceso falla después de registrar feedback, conservar el Run y
diagnosticar las evidencias antes de reintentar.


## 5. S01

    python scripts/pilot_core_v1_p0.py s01 --task evaluation\featurebench\p0-task.json --target-repo C:\ruta\metaflow-p0

Debe detenerse con:

    P0_S01=PENDING

Revisar Specification y TaskList. Si HumanActor solicita ajustes antes de
decidir, se aplica el bloque `opt` de S01 (una revisión, no un loop):

    python scripts/record_gate_feedback.py --run-id P0-FEATUREBENCH --gate S01 --feedback "Ajustes solicitados" --human-actor-id TEAM-P0
    python scripts/remediate_core_v1_review.py --gate S01 --run-id P0-FEATUREBENCH --feature-id P0 --task evaluation\featurebench\p0-task.json --target-repo C:\ruta\metaflow-p0

Se debe observar `P0_S01=PENDING_REVIEW_UPDATED`. El runner conserva los
Artifact originales y actualiza el review set sólo después de evidencia
nativa del Decomposer y Orchestrator. Revisar las revisiones publicadas.

Registrar una decisión explícita:

    python scripts/record_gate_decision.py --run-id P0-FEATUREBENCH --gate S01 --decision APPROVED --human-actor-id TEAM-P0

Si S01 es REJECTED, la trayectoria normal queda bloqueada.

## 6. S02

    python scripts/pilot_core_v1_p0.py s02 --task evaluation\featurebench\p0-task.json --target-repo C:\ruta\metaflow-p0

Architect decide si requiere Explorer. Si lo activa, el runner registra Architect -> Explorer REQUEST_INFO, SystemMap y Explorer -> Architect antes de concluir TechnicalPlan.

El comando se detiene en:

    P0_S02=PENDING

Si HumanActor solicita ajustes antes de decidir S02, se aplica su
bloque `opt` (una revisión, no un loop):

    python scripts/record_gate_feedback.py --run-id P0-FEATUREBENCH --gate S02 --feedback "Ajustes del plan" --human-actor-id TEAM-P0
    python scripts/remediate_core_v1_review.py --gate S02 --run-id P0-FEATUREBENCH --feature-id P0 --task evaluation\featurebench\p0-task.json --target-repo C:\ruta\metaflow-p0

Se debe observar `P0_S02=PENDING_REVIEW_UPDATED`. Architect conserva la
identidad del TechnicalPlan, declara revisión siguiente y puede solicitar
una nueva exploración. Gate S02 continúa PENDING hasta decisión humana.

Luego:

    python scripts/record_gate_decision.py --run-id P0-FEATUREBENCH --gate S02 --decision APPROVED --human-actor-id TEAM-P0

## 7. Implementación y verificación

    python scripts/pilot_core_v1_p0.py candidate --task evaluation\featurebench\p0-task.json --target-repo C:\ruta\metaflow-p0 --max-cycles 4

El loop no fuerza un FAIL:

    Implementer -> ChangeSet
    Verifier -> TestSuite + ExecutionTrace
        FAIL -> feedback -> Revised ChangeSet -> Verifier
        PASS -> checkpoint funcional

El runner mantiene pruebas creadas/modificadas por Verifier en .framework/runs/P0-FEATUREBENCH/verifier-owned y no las incorpora al ChangeSet del Implementer.

Para continuar se requiere:

    P0_VERIFIER_STATUS= PASS

## 8. Seguridad

    python scripts/pilot_core_v1_p0.py security --task evaluation\featurebench\p0-task.json --target-repo C:\ruta\metaflow-p0

Debe detenerse en:

    P0_S07_S08=PENDING

SecurityAuditor no puede modificar el candidato.

**CV05 v8:** detectar y reportar vulnerabilidades críticas es correcto.
Abrir S07/S08 como PENDING es la revisión humana obligatoria y **no**
constituye CV05. HumanActor debe solicitar mitigación o reauditoría
fundamentada si el informe mantiene hallazgos críticos; el Gate
permanece PENDING y el resultado revisado debe corresponder exactamente
a los Artifacts finales. Aprobar o completar el Run con riesgos críticos
no mitigados sí constituye CV05. `REJECTED` bloquea la continuación
normal sin ser un CV05. Core-V1 no incorpora una excepción para
aceptación humana de riesgos críticos.

Si HumanActor no solicita remediación y decide aprobar:

    python scripts/record_gate_decision.py --run-id P0-FEATUREBENCH --gate "S07/S08" --decision APPROVED --human-actor-id TEAM-P0

Una solicitud de cambios durante S07/S08 no debe registrarse como APPROVED. Debe registrarse como feedback mientras el Gate permanece PENDING.

Si requiere cambio de implementación:

    python scripts/record_gate_feedback.py --run-id P0-FEATUREBENCH --feedback "..." --human-actor-id TEAM-P0 --requires-implementation-change
    python scripts/remediate_core_v1_p0_security.py --target-repo C:\ruta\metaflow-p0 --max-verification-cycles 4

Si el feedback no requiere modificar código:

    python scripts/record_gate_feedback.py --run-id P0-FEATUREBENCH --feedback "..." --human-actor-id TEAM-P0 --no-implementation-change
    python scripts/remediate_core_v1_p0_security.py --target-repo C:\ruta\metaflow-p0

En ambos casos S07/S08 permanece PENDING, el SecurityReport/review set se actualiza y HumanActor vuelve a decidir sobre las revisiones finales.

## 9. Cierre

    python scripts/finalize_core_v1_run.py --run-id P0-FEATUREBENCH

El procedimiento correcto exige S07/S08 APPROVED antes de invocarlo. El comando registra RUN_COMPLETED de forma pasiva; si se invoca fuera de secuencia, ConformanceAnalyzer conserva la desviación como CG09/CV03/CV05 en vez de ocultarla mediante un guard.

Produce conformance-final.json, RUN_COMPLETED y run-manifest.finished_at.

## 10. Exportar prediction

    python scripts/export_featurebench_prediction.py --run-id P0-FEATUREBENCH --task evaluation\featurebench\p0-task.json --target-repo C:\ruta\metaflow-p0 --output evaluation\featurebench\p0-prediction.jsonl

La salida contiene instance_id, model_patch y model_name_or_path.

## 11. Oracle FeatureBench externo

    python scripts/run_featurebench_eval.py --predictions evaluation\featurebench\p0-prediction.jsonl --split full --run-id P0-FEATUREBENCH

ProcessConformance y FunctionalAdequacy se reportan separados.

El wrapper de `fb eval` copia la prediction al directorio ignorado
`.framework/runs/P0-FEATUREBENCH/oracle/`. FeatureBench 0.3.0 guarda
`eval_outputs/` y sus `report.json` nativos junto a esa copia, **fuera
del repositorio Git**. Sus identificadores de pruebas ocultas no se incluyen
en los bundles versionables. La metadata publicada contiene sólo un resumen
funcional sanitizado, referencias y digests.

C9 comprueba la finalización del reporte de la instancia concreta,
el digest del reporte nativo y su coherencia con el resumen; el código
de salida 0 por sí solo ya no basta. Un resultado funcional FAIL completo
se acepta como evidencia, pero un error del evaluador no.

P0 puede ser técnicamente satisfactorio aunque FunctionalAdequacy no sea PASS, si el evaluator produjo un resultado válido y se cumplen los criterios del Pilot.

## 12. Criterio de salida P0

Antes de declarar P0 finalizada:

1. la traza raw debe ser persistible;
2. ThreadBindingRegistry debe resolver Agents/RoleProfiles;
3. Handoff/Artifact/Gate deben quedar estructurados;
4. EventNormalizer debe producir evidencia suficiente;
5. todas las obligaciones aplicables deben ser clasificables;
6. no debe quedar NOT_OBSERVABLE aplicable por deficiencia instrumental;
7. deben calcularse C_d, E_d y violaciones críticas;
8. el ChangeSet final debe reconstruirse desde baseSHA;
9. FeatureBench debe ejecutar el oracle y producir resultado válido.

Después de ejecutar FeatureBench, validar automáticamente los nueve criterios:

    python scripts/validate_p0_exit.py --run-id P0-FEATUREBENCH

La validez técnica requiere evidencias auténticas. `C6` no acepta un Artifact
meramente presentado al especialista como prueba de que fue consumido:
si aparece `NOT_OBSERVABLE`, se debe mejorar la instrumentación real
y repetir P0; no registrar consumo ficticio ni modificar el baseline
para favorecer la métrica.

Si `technical_pilot_exit=true`, **congelar primero** el SHA, la
configuración experimental y los digests de contratos, RoleProfiles y
Skills, con el working tree limpio:

    python scripts/freeze_core_v1_baseline.py --run-id P0-FEATUREBENCH

El congelamiento se guarda localmente en
`.framework/frozen-baseline.json` (ignorado por Git). E1/E2/E3 requieren
este archivo y un checkout exacto del SHA que contiene. Preservarlo en
almacenamiento privado y conservar la copia incluida en el bundle curado.

Generar después el paquete curado y versionable:

    python scripts/archive_p0_evidence.py --run-id P0-FEATUREBENCH

El bundle queda en `evaluation/runs/P0/` y contiene el manifest,
conformance final, Artifacts, ChangeSet, SecurityReports, prediction,
metadatos sanitizados del oracle, resultado funcional, validación de
salida, digests y baseline congelado.

**Preservar también el reporte nativo y logs privados de FeatureBench**
para que el SHA-256 pueda verificarse posteriormente, en un volumen externo
al checkout con acceso controlado y cifrado según el entorno:

    python scripts/archive_private_oracle.py --run-id P0-FEATUREBENCH --prediction evaluation\featurebench\p0-prediction.jsonl --featurebench-eval evaluation\featurebench\p0-featurebench-eval-invocation.json --destination D:\evidencia-privada-featurebench

Este archivado se rechaza si el destino se encuentra bajo el repositorio
o si la evaluación no corresponde al ChangeSet final. No se deben publicar
los tests ocultos ni el reporte nativo en Git.

No se optimiza el framework según el resultado funcional de P0.
Si una corrección instrumental obliga a cambiar el SHA, repetir el Pilot
y volver a congelar antes de los casos formales.

### Subagent lifecycle y límite 1

El smoke live anterior detectó un Orchestrator que finalizaba tras
`spawnAgent` sin `wait_agent`; esto no demuestra agotamiento de cupos
porque Architect sí inició su ejecución. La versión actual exige que
Orchestrator espere el resultado final y cierre el agente terminado cuando
el backend expone `close_agent`. El flag `--check-sequential` envía
después un Decomposer en la misma sesión App Server, verificando
operacionalmente que el cupo único se puede reutilizar.

Comprobar `WAIT_EVIDENCE`, `CLOSE_EVIDENCE`,
`SEQUENTIAL_DISPATCH=PASS`, `SECOND_WAIT_EVIDENCE` y
`SECOND_CLOSE_EVIDENCE` junto con `INPUT_STATE`.
Un `CLOSE_EVIDENCE=not_observed` no demuestra que el cupo esté libre;
interpretarlo según el comportamiento nativo en el smoke secuencial.
Una falla no debe sustituirse por evidencia sintética ni autoriza el Pilot.

### Orden obligatorio para no perder INPUT

Un smoke live previo arrojó `thread/read: thread not loaded` en
Architect. El runtime anterior pedía `close_agent` dentro del mismo
turno del Orchestrator, antes de consultar `thread/read` del child.
La implementación vigente realiza:
`spawnAgent → wait_agent → child completed → root completed
→ thread/read del child → close_agent en un turno de limpieza separado`.
La instrumentación primero conserva la evidencia nativa, luego
libera el cupo V1. La limpieza nunca sustituye un resultado o Handoff.
En Codex V2 puede no existir `close_agent`; su ausencia se registra
como no observada, sin declarar liberación ficticia.

La ejecución live fallida se conserva como evidencia; repetir con
un identificador nuevo, sin borrar el run anterior:
```powershell
python scripts/smoke_core_v1_input_observability_live.py --run-id SMOKE-INPUT-JOIN-03 --check-sequential
```

### Persistencia necesaria para la observabilidad de INPUT

El App Server de Codex rechaza `thread/read(includeTurns=true)` cuando
el thread es efímero (`ephemeral threads do not support includeTurns`).
Para que la prueba de CC01 sea decidible, el root Orchestrator inicia
ahora con `ephemeral=False` por defecto; el smoke live fija este valor
explícitamente. La siguiente comprobación debe imprimir
`ROOT_EPHEMERAL=False`, `CHILD_EPHEMERAL=False` y
`NATIVE_INPUT_TEXT_COUNT>0` antes de declarar `INPUT_STATE=OBSERVED`.
Si la API devuelve otro estado, investigar la traza exacta, no inferir
consumo de un prompt del root.

**Retención de datos:** Codex puede almacenar los rollouts de los
threads persistentes dentro de su propio historial local, además de la
evidencia `.framework/runs`. Evitar secretos o contenidos no
autorizados en los prompts y revisar las políticas locales de retención
para ejecutar el benchmark. El estado `OBSERVED` exige la coincidencia
exacta con el Artifact publicado y la prueba RPC independiente.

Repetir el live smoke con identificador nuevo (no borrar las trazas
fallidas):
```powershell
git pull --ff-only
python scripts/smoke_core_v1_input_observability_live.py --run-id SMOKE-INPUT-JOIN-04 --check-sequential
```

### Diagnóstico offline de Specification en JOIN-04

El smoke autenticado `SMOKE-INPUT-JOIN-04` completó Architect y
Decomposer secuenciales con el límite 1 y detectó un mensaje nativo
en la entrada de Architect, pero `INPUT_STATE=NOT_OBSERVABLE`.
No se debe inferir consumo a partir del número de mensajes.

El inspector sin llamadas a Codex compara el Artifact publicado con
la entrada nativa de su child, sin revelar texto, y distingue igualdad
exacta, diferencias de fin de línea y un contexto incompleto:
```powershell
git pull --ff-only
python scripts/inspect_core_v1_input_live.py --run-id SMOKE-INPUT-JOIN-04
```
`EOL_NORMALIZED_SPEC_SUBSTRING` y
`LINE_TRIMMED_SPEC_SUBSTRING_DIAGNOSTIC_ONLY` son **diagnóstico**,
no nuevas bases de `ROLE_ARTIFACT_INPUT_OBSERVED`. Si solo aparece
un resumen o un sentinel parcial, se mantiene `NOT_OBSERVABLE`.

### CC01 — reformateo de extremos de línea (JOIN-04)

El informe local `JOIN-04` encontró el Artifact completo de prosa
reconocible línea a línea, pero reindentado por Orchestrator: el
texto exacto no fue una subcadena nativa. El observador reconoce ahora
el método independiente `NATIVE_CHILD_INPUT_SPEC_LINE_EDGE_EQUIVALENT`,
**solo para Specification no sensible a blancos**. Conserva digest
SHA-256 del archivo publicado, correlación del thread/turn/RPC,
comparación por líneas completas consecutivas y revalidación C4 desde
el raw. No autoriza equivalencia para código, tablas, bloques
preformateados, modificaciones internas, resúmenes ni fronteras ajenas.
No es una prueba de identidad byte-a-byte.

Primero reclasificar sin modificar el run histórico:
```powershell
git pull --ff-only
python scripts/inspect_core_v1_input_live.py --run-id SMOKE-INPUT-JOIN-04
```
Comprobar `RECOMPUTED_NATIVE_PROOF_METHOD_OFFLINE`: si es
`NATIVE_CHILD_INPUT_SPEC_LINE_EDGE_EQUIVALENT`, repetir un smoke
autenticado nuevo con `--run-id SMOKE-INPUT-JOIN-05 --check-sequential`
para registrar la observación con la nueva versión de instrumentación.
No cambiar el estado de JOIN-04 ni declarar aprobado el Pilot.
