# Procedimiento común P0/E1/E2/E3 — ruta nativa D21/D22

Este es el procedimiento vigente. Los documentos `RUNBOOK_P0.md`,
`RUNBOOK_P0_OBSERVACIONAL.md` y `RUNBOOK_EXPERIMENTS.md` son antecedentes
históricos; sus comandos prescriptivos, C1–C9 y C_d/E_d no son criterios
formales de salida. La [enmienda D22](../methodology/ENMIENDA_PREPILOT_METODO_CUALITATIVO_D22.md),
el [protocolo](../methodology/PROTOCOLO_AUDITORIA_CUALITATIVA_CORE_V1.md)
y las [obligaciones v8](../obligations/obligaciones_conformidad_core_v1_v8.md)
conservan su autoridad.

## 1. Entorno y baseline

Usar PowerShell desde la raíz de este repositorio, Python >=3.12 en un `.venv`
propio, `pip install -e '.[test]'`, FeatureBench CLI 0.3.0 y Codex CLI 0.166.0.
Instalar FeatureBench desde la distribución oficial en este entorno y verificar
`python -c "import importlib.metadata as m; print(m.version('featurebench'))"`.
`codex --version` y `.codex/config.toml` deben corresponder a
`experimental-config.json`. Disponer de un `auth.json` privado fuera del repo;
no copiarlo a Git.

Después de la revisión, commit autorizado y árbol limpio, el investigador
crea `core-v1-p0-recovery-candidate` sobre el commit aprobado para un nuevo P0;
conserva `core-v1-p0-candidate` y `core-v1-p0-prepared-candidate` en sus commits históricos. Tras auditar P0,
registra su decisión y asigna `core-v1-experimental-baseline` al commit
aprobado para E1–E3. Las etiquetas son refs Git locales/versionables; una
etiqueta no sustituye la decisión documentada. No mover etiquetas después de
iniciar el caso correspondiente. El CLI exige HEAD limpio e igualdad exacta
con la etiqueta requerida. Para E1–E3, usar el mismo commit y configuración.
Si el archivo curado ensucia el árbol, conservarlo en un worktree o rama de
evidencia separada; el worktree ejecutable queda limpio sobre el tag.

El manifiesto candidato se genera después del commit, antes de P0, con
`python scripts/experiment_manifest.py --output RUTA_PROTEGIDA_NUEVA.json`.
Incluye versión de esquema, HEAD y SHA-256 de los blobs Git de **todos** los archivos
versionados salvo los directorios de evidencia de runs. Exige un árbol limpio;
así los finales de línea del checkout no cambian los digests. Verificarlo después con
`python scripts/experiment_manifest.py --verify RUTA_PROTEGIDA_NUEVA.json`.
Guardar el manifiesto fuera del checkout ejecutable y vincular su digest a
la evidencia curada. El preflight formal exige el tag y ese manifiesto exacto.
No editar el commit ejecutable para agregar el manifiesto.

El investigador crea `core-v1-p0-recovery-candidate` sobre el commit revisado
solo después de autorizar el nuevo piloto. No se crea ni mueve ningún tag
durante la corrección del adaptador.
Después de P0, puede crear `core-v1-experimental-baseline` sólo tras aprobar
una evaluación instrumental explícita. Para E1–E3, `--approval-record` apunta
a un JSON externo con `decision="APPROVED"`, `human_actor_id`,
`decided_at_utc`, `framework_head`, `manifest_sha256`, `p0_run_id`,
`p0_evidence_index_ref`, `p0_evidence_index_sha256`,
`instrumentation_assessment_ref` e `instrumentation_assessment_sha256`.
La evaluación referida debe contener `p0_run_id`, `human_actor_id` e
`instrumentation_sufficient=true`. El programa comprueba estructura y hashes;
la autenticidad de la firma/decisión corresponde al investigador. No usar
`freeze_core_v1_baseline.py` ni `validate_p0_exit.py` en esta ruta: pertenecen
al procedimiento histórico C1–C9.

## 2. Entrada oficial y checkout

Elegir `$case` como P0, E1, E2 o E3 y un `$runId` irrepetible. La identidad
seleccionada está en `cases.json` y el runbook del caso. La acción `stage`
carga la fila oficial de `LiberCoders/FeatureBench` V1.1, split `full`,
fijada al commit de `experimental-config.json`. Verifica instancia,
repositorio, base y procedencia de la caché; lee sólo columnas permitidas,
aplica la sanitización existente y guarda el descriptor en
`evaluation/featurebench/inputs/$runId/`. Gold patch, test patch,
FAIL_TO_PASS y PASS_TO_PASS quedan fuera del descriptor y de CODEX_HOME.
La descarga usa una caché privada externa al framework, checkout y raíces
publicables. El proceso del agente recibe un `HF_HOME` vacío y sin token HF.
Una caché compartida preexistente no se borra; su inaccesibilidad física desde
el sandbox Windows requiere prueba live y permanece `NOT_VERIFIED` hasta ella.

Crear una ruta externa **nueva y todavía inexistente** para el workspace del
intento. El commit `base_sha` de la fila es `source_base_sha`, no el Git inicial
que recibirán los agentes. `prepare` usa el `RuntimeHandler` de `fb infer`
0.3.0 en la imagen oficial: restaura `/testbed`, aplica el mask patch con LF,
elimina las pruebas F2P, ejecuta `apply_environment_fixes`, retira bytecode y
reinicia Git. El adaptador transfiere ese árbol a Windows, rechaza enlaces no
representables y exige el mismo Git tree SHA antes de crear un Git nuevo de un
solo commit. Si esa igualdad falla, la preparación se bloquea.
Antes de habilitar agentes, una segunda preparación desechable ejecuta únicamente
los pasos previos al patch del agente de `fb eval` 0.3.0 y exige el mismo árbol;
no ejecuta pruebas ni el oracle funcional.

El manifiesto `inputs/$runId/preparation.json` registra `source_base_sha`,
`prepared_base_sha`, `prepared_tree_sha`, árbol Linux, imagen y digest local,
árbol previo al patch del evaluador,
revisión del dataset, versión y digests de las implementaciones oficiales de
inferencia y evaluación, y hash del enunciado; su SHA-256
se conserva en `preparation.sha256`. No contiene patch, IDs de pruebas ni
contenido oculto. Los scripts vuelven a verificar este vínculo antes de cada
preflight, run y export. El `base_sha` del run y de EvaluationPatch es el
`prepared_base_sha`; el descriptor conserva el commit original.

```powershell
$case = 'P0' # sustituir por el label del runbook específico
$target = 'RUTA_ABSOLUTA_DEL_CHECKOUT_EXTERNO'
if (Test-Path -LiteralPath $target) { throw 'El workspace preparado debe ser nuevo' }
```

```powershell
$env:PYTHONPATH = 'src'
$runId = $case + '-' + [DateTime]::UtcNow.ToString('yyyyMMdd-HHmmss') + '-' + [guid]::NewGuid().ToString('N').Substring(0,8)
$auth = Join-Path ([Environment]::GetFolderPath('UserProfile')) '.codex\auth.json'
$baselineManifest = 'RUTA_PROTEGIDA_DEL_MANIFIESTO_DEL_COMMIT.json'
$approvalArgs = @() # E1-E3: @('--approval-record', 'RUTA_PROTEGIDA_DE_LA_APROBACION.json')
python scripts/run_experiment.py stage --case $case --run-id $runId --target-repo $target
python scripts/run_experiment.py prepare --case $case --run-id $runId --target-repo $target --baseline-manifest $baselineManifest @approvalArgs
# Tras prepare, retirar únicamente la caché privada regenerable del staging;
# conservar su directorio raíz vacío. No borrar descriptor ni manifiestos.
# `check` también bloquea si detecta copias FeatureBench en cachés conocidas.
python scripts/run_experiment.py check --case $case --run-id $runId --target-repo $target --baseline-manifest $baselineManifest @approvalArgs
```

## 3. Preflight y ejecución

El live preflight es un probe instrumental con sufijo `-LIVE` y evidencia
propia; no es el caso funcional. Rechazos de D27 o Skills no deben elevarse
a PASS sin prueba. El preflight determinista vincula reporte, run, task y
manifiesto de preparación. No usar un checkout del commit original como
workspace del agente.

```powershell
python scripts/run_experiment.py live-preflight --case $case --run-id $runId --target-repo $target --baseline-manifest $baselineManifest @approvalArgs --auth-file $auth
python scripts/run_experiment.py preflight --case $case --run-id $runId --target-repo $target --baseline-manifest $baselineManifest @approvalArgs
python scripts/run_experiment.py run --case $case --run-id $runId --target-repo $target --baseline-manifest $baselineManifest @approvalArgs --auth-file $auth
```

El último comando inicia **un** root Orchestrator nativo por App Server.
El investigador revisa las revisiones físicas y digests presentados en
S01, S02 y S07/S08 y decide explícitamente. Un Gate PENDING, REJECTED,
o un error instrumental se conserva como resultado; no se inventa aprobación
ni se repite el mismo run ID. El Orchestrator decide delegaciones; Python
sólo transporta, observa, captura y solicita decisiones.

## 4. Exportación y evaluación externa

Sólo cuando existe un EvaluationPatch verificable de la candidata exacta:

```powershell
python scripts/run_experiment.py export --case $case --run-id $runId --target-repo $target --baseline-manifest $baselineManifest @approvalArgs
python scripts/run_experiment.py evaluate --case $case --run-id $runId --target-repo $target --baseline-manifest $baselineManifest @approvalArgs
```

El exportador exige manifiesto, instancia, tarea, base, bytes y hash del patch.
El evaluador vuelve a cotejar los bytes de `model_patch` con EvaluationPatch.
`fb eval` es oracle funcional externo; su reporte raw queda en el run
protegido y no llega a los agentes. FAIL funcional no equivale a fallo
instrumental. Si no existe patch válido, registrar la ausencia y auditar
la ejecución incompleta, sin crear una predicción ficticia.

## 5. Auditoría, archivado e integridad

Conservar `.framework/runs/$runId` (publicación) y
`.framework/observer-runs/$runId` (observador D27), además del probe `-LIVE`.
El archivo curado se crea una sola vez:

```powershell
python scripts/run_experiment.py archive --case $case --run-id $runId
```

`evaluation/runs/$case/$runId/evidence-index.json` contiene identidad,
estado, completitud y SHA-256 de archivos protegidos, sin copiar raw, credenciales,
CODEX_HOME ni resultados ocultos del oracle. Verificar cada digest contra
el almacenamiento protegido antes de publicar el índice. El archivo curado
puede versionarse en rama/worktree de evidencia independiente. La rama
privada no reemplaza cifrado ni control de acceso; contenido sensible sólo
en almacenamiento protegido. No modificar evidencias históricas.
Si la matriz cualitativa ya existe, agregar `--d22-matrix RUTA_MATRIZ.md` al
comando de archivado. Se verifica cobertura estructural de IDs v8; el
dictamen humano no se sintetiza. Sin matriz se registra `PENDING`.

Aplicar obligaciones v8 individualmente con SATISFIED, VIOLATED,
NOT_OBSERVABLE o NOT_APPLICABLE, evidencia, contraevidencia, procedencia y
justificación. Evaluar por separado correspondencia PIM→PSM,
ProcessConformance y FunctionalAdequacy. Las declaraciones semánticas de
agentes se corroboran con la traza nativa; las anomalías permanecen visibles
aunque el oracle funcione. El outcome de P0 evalúa suficiencia instrumental,
fidelidad y atribución de evidencia; no requiere PASS funcional.
