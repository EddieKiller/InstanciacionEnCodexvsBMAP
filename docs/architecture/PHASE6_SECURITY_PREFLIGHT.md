# Core V1 — Fase 6: preflight y diseño de SecurityAuditor

**Estado:** preparación revisada, **ejecución NO-GO**.  
**Autorización vigente:** solo preparación; no ejecución nativa, SecurityAuditor, Correction Loop ni FeatureBench P0.  
**Fecha:** 2026-11-14.  
**HEAD de referencia antes de este documento:** `0106a0c697e4714c7db6fb52948fe2c20656d5c4`.  
**Checkpoint histórico:** `SMOKE-CORE-V1-CANDIDATE-correction-loop-pass-20261113-132430`; instrumentación `6af8837714d3ff17e0a133312585dd7211207d8a`.  
**ZIP original SHA-256:** `1d3e5a182c33485a405fd9e98a3aa9738bc9f64fb51cc08f70136a621a9d5266`.  
**Sustento:** auditoría fase 5 del ZIP; `MANIFEST_CORE_V1_FINAL.md`, obligaciones v8, `.framework/contracts.toml`, código de scripts y analizador en GitHub.

## Objetivo
Observar SecurityAuditor después de `VERIFICATION_RECORDED PASS` para **ChangeSet r2**, `TestSuite r1`, `ExecutionTrace r2`; acreditar `CHI11`, publicar `SecurityReport r1`, correlacionar `CHI12`, registrar `SECURITY_AUDIT_RECORDED` y solicitar **S07/S08 PENDING**, sin Gate decidido ni RUN_COMPLETED. Esta evidencia no acredita automáticamente calidad técnica del reporte, ausencia de riesgos, cierre formal ni C1–C9 completos.

## Disponibilidad
Los archivos `scripts/smoke_core_v1_security_checkpoint.py`, `.codex/agents/security-auditor.toml` y `.agents/skills/security-review/SKILL.md` existen. El rol tiene INPUT Specification, Codebase, ChangeSet, TestSuite y ExecutionTrace; OUTPUT SecurityReport; AccessPolicy WRITE vacía. El checkpoint histórico tiene ChangeSet r2/ExecutionTrace r2 verificados PASS y TestSuite r1; **no** tiene SecurityAuditor, CHI11 ni S07/S08.

## Bloqueos de preflight

### P6-B01 — ALTO: bootstrap potencialmente destructivo
`_checkpoint_ready()` exige que `manifest.instrumentation_version == git HEAD`. En el ZIP histórico el SHA es `6af883…`, distinto del HEAD actual. Si falla, `_ensure_checkpoint()` llama **automáticamente** a `correction.main()`, que puede llamar `candidate.main()` y `remove_tree(workspace.run_dir)`. El script usa la ruta fija `.framework/runs/SMOKE-CORE-V1-CANDIDATE`; la carpeta archivada lleva un sufijo de preservación. **No copiar el histórico a esa ruta y ejecutar el script en el HEAD actual.**

**Corrección previa obligatoria:** preflight `fail closed` y separación explícita de preparación de candidato y seguridad. No ejecutar `correction.main()` ni eliminar workspaces por un mismatch; validar ruta de salida nueva/vacía antes de cualquier escritura. Añadir test que compruebe que precondiciones fallidas nunca desencadenan creación o borrado.

### P6-B02 — ALTO: CC01 no observable pero exigido como SATISFIED
El script registra cinco INPUT de SecurityAuditor con `observe_role_artifact_input(...)` sin `observed_consumption=True`. `ConformanceAnalyzer.contract_dimension()` reconoce tales eventos como **presentación**, por lo que `CC01=NOT_OBSERVABLE` sin prueba adicional. No obstante, `process_checkpoint_valid` exige cinco boundaries `security_auditor:INPUT:*=SATISFIED`. Así, la condición de PASS no tiene soporte en la instrumentación actual.

**Corrección previa obligatoria:** observar el acceso real de cada Artifact por el thread/turn exactos, con un método nativo y digest válidos, reutilizando `observe_artifact_input` cuando proceda. No fabricar pruebas, no redefinir C1–C9 ni sustituir lectura por presentación. Añadir regresiones positivas/negativas y preservar `NOT_OBSERVABLE` ante ausencia de evidencia.

### P6-B03 — MEDIO: retorno CHI12 con correlación heredada
`CHI12` usa `runtime_correlation={call_id:None,...}`, rama histórica más débil que el correlador nativo estricto de CH08. Evaluar retirar ese envelope del retorno y exigir origen/destino exactos, root_turn_id, completaciones nativas exitosas, misma sesión y referencias de transiciones. Agregar regresiones de falsos positivos.

### P6-B04 — ALTO: identidad de instrumentación
No alterar `run-manifest.json` histórico ni afirmar que las etapas antiguas se ejecutaron con código actual. Elige **antes de ejecutar** una modalidad aprobada:
- **A: continuación en copia del run histórico con procedencia por etapas**, anclando la entrada al SHA original, documentando explícitamente cualquier cambio de instrumentación para seguridad. Reduce costo; no acredita por defecto un run homogéneo de un solo SHA.
- **B: ejecución sintética integral nueva en workspace aislado**, tras corregir runner y con autorización separada para reconstruir Correction Loop. Tiene mejor coherencia para validar un flujo end-to-end bajo un baseline único, pero mayor costo.

Ninguna modalidad está autorizada para ejecución todavía.

### P6-B05 — MEDIO: calidad del SecurityReport
El output nativo exige un Markdown no vacío y `critical_unmitigated` booleano. El informe debe evaluarse además cualitativamente: scope exacto, cambios inspeccionados, trust boundaries, hallazgos con evidencia/ruta, severidad, impacto, mitigaciones, riesgos residuales y límites. `critical_unmitigated=true` no es permiso para cerrar: el Gate continúa PENDING.

## Condiciones de aceptación posteriores al GO de ejecución

1. HEAD, ambiente, versiones, configuración, identidad de run y SHA de artifacts documentados; ZIP histórico preservado.
2. `ChangeSet r2` y `ExecutionTrace r2`, asociados a TestSuite r1 y `VERIFICATION_RECORDED PASS`; `CA15:ChangeSet:r2=SATISFIED`.
3. Un único SecurityAuditor lógico y nativo, sin spawns inesperados; `CHI11` y `CHI12` con referencias exactas, `CH08` sustentado en runtime real.
4. El consumo real de los cinco INPUT no debe afirmarse sin evidencia; un `CC01 NOT_OBSERVABLE` no se vuelve SATISFIED por la presentación.
5. `SecurityReport r1` publicado y enlazado con `SECURITY_AUDIT_RECORDED`; evaluación independiente de sus hallazgos.
6. Workspace de producción idéntico antes/después y ausencia de remediación autónoma.
7. `ST07=SATISFIED`, `ST08=SATISFIED`, `CA09=SATISFIED`, `CG03=SATISFIED`; `ST09/ST10` aún no aplicables al checkpoint.
8. Una solicitud `S07/S08=PENDING` y ningún `GATE_DECIDED` ni `RUN_COMPLETED`; `CG09/CV05` no se infieren como cierre satisfactorio.
9. Salidas raw, bindings, artifacts, logs, reporte, snapshots y SHA-256 preservados bajo nuevo nombre de run y auditados después desde ChatGPT.
10. No ejecutar FeatureBench P0 ni fases posteriores.

## Responsables y puerta de decisión

| Paso | Responsable | Estado |
|---|---|---|
| Diagnóstico de preparación y criterios | ChatGPT | Realizado |
| Endurecer bootstrap, prueba de consumo y CHI12 con regresiones | ChatGPT | PENDIENTE |
| Validación de código CI y diff | ChatGPT | PENDIENTE |
| Preflight Windows de solo lectura | Codex de VS Code | PENDIENTE |
| Elegir A/B y autorizar ejecución nativa concreta | Usuario | PENDIENTE |
| Ejecución SecurityAuditor (solo después del GO) | Codex de VS Code | BLOQUEADO |
| Auditoría independiente de fase 6 | ChatGPT | BLOQUEADA |

**Restricción:** no ejecutar `smoke_core_v1_security_checkpoint.py`, `smoke_core_v1_correction_loop.py`, `smoke_core_v1_candidate.py` ni ningún runner nativo durante la preparación. La aprobación del presente diseño no autoriza agentes, riesgo residual, cierre ni P0.


## Resultado de hardening preparatorio — sin ejecución nativa (14-11-2026)

**P6-B01 — Corregido en código:** `_ensure_checkpoint` falla de forma explícita ante cualquier precondición insatisfecha. Se eliminó el fallback implícito hacia `correction.main()`/reconstrucción. Las regresiones incluyen un directorio con sentinela que debe permanecer intacto al rechazar un checkpoint.

**P6-B02 — Instrumentado, pendiente de prueba nativa positiva:** SecurityAuditor utiliza ahora `run_core_v1_case._observe` para los cinco INPUT. El prompt solicita lecturas reales de los cuatro artifacts documentales mediante operaciones separadas, y de código de producción. Una entrada sin prueba sigue `PRESENTED` y `CC01=NOT_OBSERVABLE`, sin fingir consumo. El checkpoint solamente podrá acreditar todos los CC01 cuando la traza nativa efectivamente soporte las lecturas.

**P6-B03 — Corregido en código:** se eliminó el `runtime_correlation` construido para `CHI12` y se usará el correlador de retorno nativo estricto cuando aparezcan completaciones y bindings auténticos. Se agregaron regresiones con retorno de security_auditor, rootTurnId equivocado, identidad errónea y sesión distinta.

**P6-B04 — Abierto:** el run histórico y el HEAD actual tienen identidades de instrumentación distintas; al fallar el preflight, el runner detendrá la ejecución, sin recrear el run. Para proseguir debe acordarse explícitamente un checkpoint aislado y su política de procedencia. No cambiar el manifest original ni omitir validaciones.

**Validación automatizada:** en el commit de código `52e7d9c2feabef7695895b4c74db3a414495c022`, los workflows
[43660084206](https://github.com/EddieKiller/agent-integration-framework-core-v1/actions/runs/43660084206) y
[43660089047](https://github.com/EddieKiller/agent-integration-framework-core-v1/actions/runs/43660089047)
concluyeron con **163/163 PASS** y protocolo simulado. Esta evidencia es insuficiente para certificar lectura de inputs o CHI12 en un run real.

**Estado revisado:** preflight de diseño e instrumentación preparatoria listo; **NO-GO de ejecución** hasta decidir P6-B04, pasar preflight Windows con un checkpoint elegible y obtener autorización expresa para la ejecución nativa concreta. FeatureBench P0 sigue bloqueado.


## Preparación alternativa B: fases 6.1–6.3 (15-11-2026 UTC)

**Modalidad seleccionada:** nuevo run sintético integral con un único SHA de
instrumentación, sin mezclar registros históricos. La ejecución está
**NO AUTORIZADA**: esta sección documenta el preflight y el diseño.

### Identidad explícita

La variable `CORE_V1_SYNTHETIC_RUN_ID` se configura dentro del proceso del
lanzador y se comparte al importar candidate/correction/security. Su formato
obligatorio es `SMOKE-CORE-V1-SECURITY-YYYYMMDD-NN`; ejemplo:
`SMOKE-CORE-V1-SECURITY-20261114-01`. El `FEATURE_ID` y los IDs de Artifacts
derivan del mismo identificador; Agent IDs, Handoff IDs, directorios y
RunManifest también quedan bajo esa identidad. El ID legacy existe solo
para compatibilidad de imports/tests; no es ejecutable sin un ID nuevo.

`CORE_V1_SYNTHETIC_BASELINE_SHA` fija el HEAD exacto. El lanzador exige
`--expected-sha` con SHA de 40 dígitos y comprueba Git HEAD/branch/tree
limpio. Cada script directo también verifica ese SHA antes de escribir o
iniciar Codex. Las etapas de continuación verifican los tres campos
`instrumentation_version`, `normalizer_version` y `analyzer_version`
del manifest, además de `run_id`, `instance_id`, `target_repo_path`
y directorio candidato.

### Lanzador de tres etapas (sin replay implícito)

`scripts/run_core_v1_synthetic_stage.py` admite:

- `--stage candidate --preflight`: solo lectura, exige que el run **no exista**;
- `--stage candidate --execute`: reserva el directorio mediante
  `mkdir(exist_ok=False)` y crea el checkpoint **Verifier r1 FAIL esperado**;
- `--stage correction --preflight`: solo lectura, requiere candidato r1
  publicado, `VERIFICATION_RECORDED FAIL`, comando observado FAIL,
  referencias exactas ChangeSet/TestSuite/ExecutionTrace y misma versión;
- `--stage correction --execute`: continúa el run **sin** invocar
  `candidate.main()`; exige ChangeSet r2 y Verifier r2 PASS;
- `--stage security --preflight`: solo lectura, requiere el r2 PASS,
  referencias exactas y ausencia de SecurityAuditor/Report/Gate;
- `--stage security --execute`: ejecuta únicamente el checkpoint de
  seguridad, con S07/S08 PENDING. Nunca reconstruye automáticamente
  sus predecesores.

Un run que colisiona con el ID pedido aborta, sin `remove_tree` ni
sobrescritura. Una ejecución fallida se preserva y no se reinicia con el
mismo ID. El checkpoint histórico de fase 5 permanece intacto.

### Preflight Windows de fase 6.4 — SOLO lectura

Desde PowerShell, después de sincronizar y verificar que Git esté limpio:

```powershell
$head = git rev-parse HEAD
$runId = "SMOKE-CORE-V1-SECURITY-20261114-01"
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts\run_core_v1_synthetic_stage.py `
    --run-id $runId --expected-sha $head --stage candidate --preflight
git status --short
```

**Los comandos anteriores no lanzan agentes**. La salida de preflight debe
incluir `status=PASS`, `execution_started=false`, identidad del run,
`framework_head`, versión de Codex, configuración, Python y ruta nueva
inexistente. El operador debe contrastar `$head` con el commit congelado
aprobado desde ChatGPT; no sustituir el SHA al encontrar discrepancias.

### Límites y gates

1. **Fase 6.3:** pruebas unitarias, protocolo simulado, CI y diff limpios
   sobre el commit final. El commit final es el SHA congelado; cualquier
   cambio posterior exige nuevo baseline y run ID.
2. **Fase 6.4 (Codex VS Code):** solamente pytest, Git y preflight
   `--stage candidate --preflight`; no invocar `--execute`.
3. **Fase 6.5 (ChatGPT + usuario):** auditar el preflight, decidir GO/NO-GO
   y pedir autorización **explícita** para el nuevo ciclo nativo.
4. **Fase 6.6:** después de autorización, ejecutar candidate y correction
   como acciones separadas, preservar snapshots/errores.
5. **Fase 6.7:** ChatGPT audita r1/r2 y los checkpoints antes de pedir
   una segunda autorización para `--stage security --execute`.
6. **Fase 6.8/6.9:** SecurityAuditor nativo y auditoría independiente,
   sin S07/S08 aprobado, RUN_COMPLETED ni FeatureBench P0.

La distinción entre una ejecución simulada en CI y una ejecución
autenticada nativa en Windows sigue siendo obligatoria.
