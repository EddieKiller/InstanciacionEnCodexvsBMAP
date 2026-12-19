# Runbook D30 — ensayo diagnóstico nativo pre-P0 en Windows Terminal

Este procedimiento lo ejecuta manualmente el investigador, en una misma ventana de PowerShell. El ejemplo prepara **Case10** sobre la tarea sintética de normalización de nombres de usuario. Para otro caso, asignar un nuevo `$case` y `$target`, mantener una fuente y base verificadas y generar identificadores nuevos. No reutilizar evidencia ni checkouts de ensayos anteriores.

Es un ensayo diagnóstico, no P0 ni FeatureBench oficial. Véase el [cierre instrumental D30](../../docs/decisions/D30_INSTRUMENTAL_CLOSURE_20261120.md). Los preflights verifican preparación instrumental; la conformidad del framework requiere auditoría D22 con la traza nativa.

El runner puede observar un cierre canónico (`S07/S08`) o dos Gates finales separados (`S07`, `S08`). Este último se etiqueta `SPLIT_NONCANONICAL`: permite examinar el resultado funcional si sus decisiones auténticas y demás controles pasan, pero conserva la desviación para D22. `RUN_COMPLETED_OBSERVED`, `process_state=STOPPED` y `app_server_exit_code=0` no demuestran por sí solos que se haya capturado un parche. Sólo `capture_status=EVALUATION_PATCH_CAPTURED`, un manifiesto íntegro y la exportación verificada acreditan una candidata exportable.

## Paso 1 — Preparar el entorno y crear el checkout externo

Partir de un **commit previamente aprobado por el investigador**. El Paso 1 obtiene su SHA completo automáticamente del HEAD local, comprueba que coincide con el HEAD remoto de la rama y lo conserva en `$frameworkHead` durante toda la sesión. El manifiesto del run y los preflights registran y verifican esa identidad. Esta comprobación de igualdad no constituye aprobación científica por sí misma. No se solicita ingresar el SHA ni se realiza `git pull` automáticamente. Si el HEAD local difiere del remoto, detenerse, sincronizar con `git pull --ff-only` sobre un working tree limpio y recomenzar el Paso 1. Este bloque crea un checkout nuevo; detenerse si ya existe.

```powershell
$ErrorActionPreference = 'Stop'
Set-Location 'C:\Users\EQUIPO\Documents\proyecto_de_titulo\Repositorios\agent-integration-framework-core-v1'
$branch = 'feature/codex_home_native_publication'
if ((git branch --show-current).Trim() -ne $branch) { throw 'Rama inesperada.' }
if (git status --porcelain) { throw 'Framework no limpio; confirmar primero la documentación.' }
$frameworkHead = (git rev-parse HEAD).Trim().ToLowerInvariant()
if ($LASTEXITCODE -ne 0 -or $frameworkHead -cnotmatch '^[0-9a-f]{40}$') { throw 'HEAD de framework inválido.' }
$remoteLine = @(git ls-remote --exit-code origin "refs/heads/$branch")
if ($LASTEXITCODE -ne 0 -or $remoteLine.Count -ne 1) { throw 'No se pudo verificar el HEAD remoto; no iniciar.' }
$remoteHead = ($remoteLine[0] -split '\s+')[0].ToLowerInvariant()
if ($frameworkHead -ne $remoteHead) { throw 'HEAD local distinto del remoto; sincronizar con git pull --ff-only antes del Paso 1.' }
python --version
if ($LASTEXITCODE -ne 0) { throw 'Python no disponible.' }
git --version
if ($LASTEXITCODE -ne 0) { throw 'Git no disponible.' }
codex.cmd --version
if ($LASTEXITCODE -ne 0) { throw 'Codex CLI no disponible.' }
$env:PYTHONPATH = 'src'

$case = 'CASE10'
$repoName = 'local/username-normalization-synthetic'
$source = 'C:\Users\EQUIPO\Documents\proyecto_de_titulo\Repositorios\core-v1-h1-synthetic-target'
$target = 'C:\Users\EQUIPO\Documents\proyecto_de_titulo\Repositorios\core-v1-prep0-case10-clean-20261121-01'
$base = '3abfdb4a390a7f0a73305dcde899261cad721bca'
$task = (Resolve-Path '.\evaluation\pre_p0\cases\username-normalization\task.md').Path
$expectedTaskSha = '3e333d6693618e8078fcb505ab4c33dadf746eafef5d5b4dd89d5699b227931c'
if ((Get-FileHash -LiteralPath $task -Algorithm SHA256).Hash.ToLowerInvariant() -ne $expectedTaskSha) { throw 'Tarea modificada.' }
if (-not (Test-Path -LiteralPath $source -PathType Container)) { throw 'Fuente sintética ausente.' }
# La fuente puede contener cambios de otros ensayos: Git clona objetos confirmados, no su working tree.
# Exigir que el commit congelado exista; la limpieza se comprueba en el checkout NUEVO.
$sourceObjectType = (git -C $source cat-file -t $base)
if ($LASTEXITCODE -ne 0 -or $sourceObjectType.Trim() -ne 'commit') { throw 'Commit base no disponible en la fuente sintética.' }
if (Test-Path -LiteralPath $target) { throw 'Checkout Case10 ya existe; elegir otra ruta nueva, sin sobrescribirlo.' }
git clone --no-hardlinks --quiet -- $source $target
if ($LASTEXITCODE -ne 0) { throw 'Falló el clon.' }
git -C $target checkout --quiet --detach $base
if ($LASTEXITCODE -ne 0) { throw 'No se pudo fijar la base.' }
if ((git -C $target rev-parse --show-toplevel).Trim().Replace('\','/') -ne $target.Replace('\','/')) { throw 'Raíz del checkout incorrecta.' }
if ((git -C $target rev-parse HEAD).Trim() -ne $base -or (git -C $target status --porcelain)) { throw 'Checkout nuevo no coincide con la base limpia.' }
foreach ($relative in @('README.md', 'username_utils.py', 'tests/test_username_utils.py')) {
    if (-not (Test-Path -LiteralPath (Join-Path $target $relative) -PathType Leaf)) { throw "Archivo base ausente: $relative" }
}

$auth = Join-Path ([Environment]::GetFolderPath('UserProfile')) '.codex\auth.json'
if (-not (Test-Path -LiteralPath $auth -PathType Leaf)) { $auth = Read-Host 'Ruta completa de auth.json (sólo ruta)' }
if (-not (Test-Path -LiteralPath $auth -PathType Leaf)) { throw 'auth.json ausente.' }
# No imprimir, copiar ni registrar el contenido de auth.json.
$fixtureInstanceId = "LOCAL-FIXTURE-$case"
$nonce = [guid]::NewGuid().ToString('N').Substring(0, 8)
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$liveRunId = "D30-LIVE-$case-$stamp-$nonce"
$runId = "PREP0-$case-$stamp-$nonce"
$reportDir = Join-Path $env:TEMP 'core-v1-prep0'
$liveReport = Join-Path $reportDir "live-$liveRunId.json"
$preflightReport = Join-Path $reportDir "preflight-$runId.json"
foreach ($id in @($liveRunId, $runId)) {
    if ((Test-Path ".framework/runs/$id") -or (Test-Path ".framework/observer-runs/$id")) { throw "ID ya utilizado: $id" }
}
if ((Test-Path -LiteralPath $liveReport) -or (Test-Path -LiteralPath $preflightReport)) { throw 'Ruta de reporte ya utilizada.' }
New-Item -ItemType Directory -Path $reportDir -Force | Out-Null
"HEAD=$frameworkHead; live=$liveRunId; run=$runId; fixture=$fixtureInstanceId"
```

Si cambian HEAD, tarea, base o checkout, detenerse, elegir IDs nuevos y repetir desde el Paso 1. No copiar modificaciones de ensayos anteriores al checkout. El repositorio `$source` puede estar modificado: el clon obtiene únicamente objetos Git confirmados y luego fija `$base`; se exige que el **checkout nuevo**, no la fuente, esté limpio. Nunca limpiar ni restablecer `$source` para facilitar el ensayo.

## Paso 2 — Ejecutar el probe live instrumental

El probe comprueba App Server, configuración efectiva, instrucciones, lectura física de Skills y aislamiento D27 mediante señuelos desechables; no ejecuta la tarea funcional ni solicita Gates. Exigir éxito del proceso y `PASS` individual en los controles críticos.

```powershell
python scripts/live_preflight_appserver.py --target-repo $target --base-sha $base --run-id $liveRunId --report $liveReport --auth-file $auth
if ($LASTEXITCODE -ne 0) { throw 'Probe live fallido; conservar evidencia y no continuar.' }
$live = Get-Content -LiteralPath $liveReport -Raw | ConvertFrom-Json
if ($live.instrument -ne 'D30_LIVE_APPSERVER_PREFLIGHT' -or $live.run_id -ne $liveRunId -or
    $live.framework_head -ne $frameworkHead -or $live.target_repo -ne $target -or $live.base_sha -ne $base) {
    throw 'Identidad del probe live incorrecta.'
}
foreach ($name in @('live_protocol','live_d27_isolation','live_effective_config','instructions_loaded','skills_accessible')) {
    if (@($live.checks | Where-Object { $_.name -eq $name -and $_.status -eq 'PASS' }).Count -ne 1) { throw "Control live no PASS: $name" }
}
```

`skills_discovery=NOT_VERIFIED` es admisible sólo si el App Server responde explícitamente método no disponible (`-32601`); el acceso de lectura no demuestra consumo de Skill por un especialista. Conservar el reporte y los `observer-runs/$liveRunId`.

## Paso 3 — Ejecutar el preflight funcional

Usar el mismo HEAD, checkout, tarea y base del probe, con el `$runId` nuevo. El runner repetirá la comprobación de identidad y controles antes de crear el run.

```powershell
python scripts/preflight_pre_p0_appserver.py --task-file $task --target-repo $target --base-sha $base --run-id $runId --live-report $liveReport --report $preflightReport
if ($LASTEXITCODE -ne 0) { throw 'Preflight funcional fallido; no iniciar Case10.' }
$pf = Get-Content -LiteralPath $preflightReport -Raw | ConvertFrom-Json
if ($pf.critical_failure -or $pf.instrument -ne 'D30_PRE_P0_NATIVE_APPSERVER' -or
    $pf.run_id -ne $runId -or $pf.framework_head -ne $frameworkHead -or
    $pf.task_file -ne $task -or $pf.task_sha256 -ne "sha256:$expectedTaskSha" -or
    $pf.target_repo -ne $target -or $pf.target_head -ne $base -or $pf.base_sha -ne $base) {
    throw 'Preflight obsoleto, fallido o de otra identidad.'
}
$required = @('framework_git','framework_worktree','task_input','target_checkout','new_run_id',
              'runtime_config','canonical_references','role_profiles','skills_physical',
              'credential_handling','platform','live_protocol','live_d27_isolation',
              'live_effective_config','instructions_loaded','skills_accessible',
              'protected_observer_write_denial')
foreach ($name in $required) {
    if (@($pf.checks | Where-Object { $_.name -eq $name -and $_.status -eq 'PASS' }).Count -ne 1) { throw "Control preflight no PASS: $name" }
}
if ((git rev-parse HEAD).Trim() -ne $frameworkHead -or (git status --porcelain)) { throw 'Framework cambió tras el probe.' }
if ((git -C $target rev-parse HEAD).Trim() -ne $base -or (git -C $target status --porcelain)) { throw 'Checkout cambió tras el probe.' }
"Preflight válido para $runId"
```

## Paso 4 — Iniciar Case10 interactivamente

El investigador inicia este bloque y toma personalmente las decisiones de S01, S02 y los Gates finales que solicite Orchestrator. El runner transporta y observa; no aprueba Gates por cuenta propia. `$fixtureInstanceId` identifica una prueba **local**, no una instancia oficial de FeatureBench.

```powershell
if ((git rev-parse HEAD).Trim() -ne $frameworkHead -or (git status --porcelain)) { throw 'Framework cambió.' }
if ((git -C $target rev-parse HEAD).Trim() -ne $base -or (git -C $target status --porcelain)) { throw 'Checkout cambió.' }
if ((Get-FileHash -LiteralPath $task -Algorithm SHA256).Hash.ToLowerInvariant() -ne $expectedTaskSha) { throw 'Tarea cambió.' }
if ((Test-Path ".framework/runs/$runId") -or (Test-Path ".framework/observer-runs/$runId")) { throw 'Run ID ya utilizado.' }
if (-not (Test-Path -LiteralPath $preflightReport -PathType Leaf) -or
    $pf.run_id -ne $runId -or $pf.framework_head -ne $frameworkHead -or $pf.critical_failure) { throw 'Preflight no válido.' }
python scripts/run_pre_p0_appserver.py --task-file $task --target-repo $target --repository $repoName --base-sha $base --run-id $runId --instance-id $fixtureInstanceId --auth-file $auth --preflight-report $preflightReport
```

El conjunto formal de S01 es Specification + TaskList; S02 revisa Specification + TechnicalPlan (+ SystemMap si Explorer lo produjo); el Gate canónico `S07/S08` revisa SecurityReport + ChangeSet + ExecutionTrace. Si aparecen S07 y S08 separados, decidir cada Gate real tras revisar sus Artifacts exactos y conservar esa desviación. El runner muestra contenido físico, revisiones y digests. Introducir HumanActor, `approve`, `reject`, `feedback` o `exit`, y confirmar explícitamente. `exit` deja el Gate pendiente. No editar checkout, Artifacts ni evidencias durante la sesión. `feedback` en S01/S02 aún puede detener el camino normal; conservar la interrupción. No inferir conformidad arquitectónica de una aprobación o de un parche funcional.

## Paso 5 — Inspeccionar resultado y, sólo si procede, exportar fixture local

Primero leer estado y eventos. Si el Gate queda bloqueado, revisar `gate_request_error` y sus índices; si falla el observador, revisar `instrumental_error` o `app_server_stop_error`. La ausencia de `human-decisions.jsonl` antes de una decisión es esperable y no se debe rellenar. El resultado instrumental satisfactorio requiere `RUN_COMPLETED` después de las decisiones humanas finales, `terminal_status=RUN_COMPLETED_OBSERVED`, `capture_status=EVALUATION_PATCH_CAPTURED`, referencia física a EvaluationPatch y ausencia de error de captura. `CANONICAL` corresponde a `S07/S08`; `SPLIT_NONCANONICAL` corresponde a `S07` y `S08` separados y sigue siendo un hallazgo D22. Si falta cualquier condición, conservar la evidencia y detener la exportación.

```powershell
$observerDir = ".framework/observer-runs/$runId"
$runDir = ".framework/runs/$runId"
$status = Get-Content "$observerDir/observational-execution-status.json" -Raw | ConvertFrom-Json
$status | Select-Object terminal_status,process_state,app_server_exit_code,capture_status,
    evaluation_patch_capture_ref,evaluation_patch_capture_error,artifact_identity_error,
    gate_request_error,instrumental_error,app_server_stop_error | Format-List
$decisionsPath = "$observerDir/human-decisions.jsonl"
$decisions = if (Test-Path -LiteralPath $decisionsPath -PathType Leaf) {
    @(Get-Content -LiteralPath $decisionsPath | ForEach-Object { $_ | ConvertFrom-Json })
} else { @() }
$decisions | Select-Object gate_id,outcome,human_actor_id,source_of_confirmation,gate_lifecycle_id | Format-Table -AutoSize
$events = @(Get-Content "$runDir/framework-events.jsonl" | ForEach-Object { $_ | ConvertFrom-Json })
$events | Where-Object { $_.event -in @('GATE_REQUESTED','GATE_DECIDED','RUN_COMPLETED') } |
    Select-Object event,timestamp,@{Name='gate_id';Expression={ if ($_.gate) { $_.gate.gate_id } else { $_.gate_id } }} |
    Format-Table -AutoSize
git -C $target status --short
git -C $target rev-parse HEAD
if ($status.terminal_status -ne 'RUN_COMPLETED_OBSERVED' -or
    $status.capture_status -ne 'EVALUATION_PATCH_CAPTURED' -or
    -not $status.evaluation_patch_capture_ref -or $status.evaluation_patch_capture_error) {
    throw 'No hay captura exportable; conservar evidencia y detenerse.'
}
$indexRows = @(Get-Content "$observerDir/evaluation-patch-index.jsonl" | ForEach-Object { $_ | ConvertFrom-Json })
$finalRows = @($indexRows | Where-Object { $_.capture_phase -eq 'AFTER_RUN_COMPLETED' })
if ($finalRows.Count -ne 1) { throw 'No hay una captura final única.' }
$row = $finalRows[0]
if ($row.closure_mode -notin @('CANONICAL','SPLIT_NONCANONICAL')) { throw 'Modalidad de cierre desconocida.' }
if ($status.evaluation_patch_capture_ref -ne $row.manifest_ref) { throw 'Referencia de captura distinta.' }
$manifestPath = $row.manifest_ref
$manifest = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
$patchPath = Join-Path (Split-Path -Parent $manifestPath) 'evaluation.patch'
if ('sha256:' + (Get-FileHash -LiteralPath $manifestPath -Algorithm SHA256).Hash.ToLowerInvariant() -ne $row.manifest_sha256) { throw 'Digest de manifiesto distinto.' }
if ('sha256:' + (Get-FileHash -LiteralPath $patchPath -Algorithm SHA256).Hash.ToLowerInvariant() -ne $manifest.patch_sha256) { throw 'Digest de parche distinto.' }
if ($manifest.closure_mode -ne $row.closure_mode -or $manifest.framework_head -ne $frameworkHead -or
    $manifest.task_sha256 -ne "sha256:$expectedTaskSha" -or $manifest.base_sha -ne $base -or
    $manifest.target_repo -ne $target -or $manifest.capture_phase -ne 'AFTER_RUN_COMPLETED') {
    throw 'Identidad del EvaluationPatch incorrecta.'
}
$manifest | Select-Object closure_mode,gate_ids,human_final_decisions,patch_sha256,candidate_tree,
    full_checkout_tree,replay,changed_paths,test_paths,excluded_generated_paths,provenance_status | Format-List
```

El campo `replay` registra la aplicación y verificación exacta del parche en un clon limpio. El exportador ejecuta de nuevo `validate`, incluida la comprobación del checkout y reproducción; la lectura del manifiesto por sí sola no basta. Las rutas de pruebas se excluyen del `model_patch` según la política actual; la exclusión se basa en rutas y **no demuestra autoría**. El árbol completo y las rutas excluidas permanecen como evidencia. Si sólo cambian pruebas, no hay parche funcional exportable.

Ejecutar el siguiente bloque **únicamente** si pasó la inspección anterior. Produce un descriptor y una predicción de fixture en el directorio temporal, sin llamar al evaluador oficial y sin declarar F2P/P2P. El descriptor usa exactamente el contenido UTF-8 de la tarea y el mismo `instance_id` del run.

```powershell
$descriptor = Join-Path $reportDir "fixture-task-$runId.json"
$predictionPath = Join-Path $reportDir "fixture-prediction-$runId.jsonl"
if ((Test-Path -LiteralPath $descriptor) -or (Test-Path -LiteralPath $predictionPath)) { throw 'Fixture ya existe; no sobrescribir.' }
$fixture = [ordered]@{
    label = "fixture-local-$case"
    instance_id = $fixtureInstanceId
    repository = $repoName
    base_sha = $base
    problem_statement = [System.IO.File]::ReadAllText($task, [System.Text.Encoding]::UTF8)
}
[System.IO.File]::WriteAllText($descriptor, ($fixture | ConvertTo-Json -Depth 4), [System.Text.UTF8Encoding]::new($false))
python scripts/export_featurebench_prediction.py --run-id $runId --task $descriptor --target-repo $target --output $predictionPath
if ($LASTEXITCODE -ne 0) { throw 'Exportador local rechazó la candidata; conservar el error.' }
$prediction = Get-Content -LiteralPath $predictionPath -Raw | ConvertFrom-Json
if ($prediction.instance_id -ne $fixtureInstanceId -or -not $prediction.model_patch) { throw 'Predicción local incompleta.' }
$hasher = [System.Security.Cryptography.SHA256]::Create()
try { $modelPatchSha = [System.BitConverter]::ToString($hasher.ComputeHash([System.Text.Encoding]::UTF8.GetBytes($prediction.model_patch))).Replace('-','').ToLowerInvariant() }
finally { $hasher.Dispose() }
if ("sha256:$modelPatchSha" -ne $manifest.patch_sha256) { throw 'model_patch no coincide con EvaluationPatch.' }
"Fixture local verificado: $predictionPath"
```

Conservar `$runDir`, `$observerDir`, las raíces del probe `$liveRunId`, reportes, checkout y fixture. Para D22 contrastar Artifacts, digests, Gates, decisiones, Handoffs, Skills y eventos declarados con la traza raw nativa; no reparar ni reescribir eventos históricos. Compartir sólo copias curadas, sin credenciales ni CODEX_HOME privado.
