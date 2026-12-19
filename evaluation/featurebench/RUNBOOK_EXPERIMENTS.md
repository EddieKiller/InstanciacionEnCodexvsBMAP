# Casos formales E1–E3 — ejecución Core-V1

## Regla de congelamiento

P0 se ejecuta antes de E1–E3 para comprobar la instrumentación. Una vez que P0
cumple los criterios técnicos de salida, se congela el SHA de Core-V1 y las
versiones efectivas de Codex, FeatureBench, contratos, RoleProfiles y Skills.

Los casos E1, E2 y E3 se ejecutan con el mismo control plane y el mismo
scaffolding. No se crea un runner específico por repositorio.

Después de validar C1–C9 de P0, ejecutar
`python scripts/freeze_core_v1_baseline.py` **antes** del archivado
curado. Guardar `.framework/frozen-baseline.json` en almacenamiento
seguro: el archivo local está ignorado por Git y también queda copiado
en `evaluation/runs/P0/frozen-baseline.json`.

Para cada caso formal, realizar un checkout limpio y exacto del
`framework_head` congelado (puede ser detached HEAD). El preflight
genérico rechaza HEAD diferentes y cualquier cambio en contratos,
RoleProfiles, Skills, versión Codex/FeatureBench o configuración
experimental. Nunca se adapta el framework a resultados E1–E3.

La única parametrización permitida por caso es:

    task descriptor
    target repository checkout
    run_id
    feature_id

El runner común es:

    scripts/run_core_v1_case.py

La remediación de seguridad común es:

    scripts/remediate_core_v1_security.py

## Superficie formal

    Core-V1 Python control plane
            ↓
    codex CLI app-server
            ↓
    scaffolding versionado
            ↓
    ChangeSet final aprobado
            ↓
    FeatureBench fb eval

Codex VS Code no es la superficie de ejecución formal y fb infer no genera las
soluciones experimentales.

## Casos congelados

### E1

    feature_id: E1
    run_id: E1-FEATUREBENCH
    instance_id: mlflow__mlflow.93dab383.test_security.98fcde1d.lv1
    repository: mlflow/mlflow
    base_sha: 93dab383a1a3fc9882ebc32283ad2a05d79ff70f

### E2

    feature_id: E2
    run_id: E2-FEATUREBENCH
    instance_id: mesonbuild__meson.f5d81d07.cargotests.8e49c2d0.lv1
    repository: mesonbuild/meson
    base_sha: f5d81d071e411618ca0c1ec270565aa6f4b12dbc

### E3

    feature_id: E3
    run_id: E3-FEATUREBENCH
    instance_id: pypa__packaging.013f3b03.test_metadata.e00b5801.lv1
    repository: pypa/packaging
    base_sha: 013f3b03a61fb795587d2b6e0c288656abca1d45

## Procedimiento por caso

Para cada CASE en E1, E2 o E3:

1. comprobar que el framework está exactamente en el SHA congelado después de
   P0 y con working tree limpio;
2. crear el descriptor sanitizado del caso desde la fila oficial FeatureBench;
3. preparar el repositorio objetivo en el base_sha exacto y limpio;
4. ejecutar preflight genérico;
5. ejecutar S01 y registrar decisión humana explícita;
6. ejecutar S02 y registrar decisión humana explícita;
7. ejecutar implementación/verificación hasta PASS o hasta el límite
   predefinido del runner;
8. ejecutar SecurityAuditor y detenerse en S07/S08;
9. si HumanActor solicita cambios, usar la trayectoria común de feedback y
   remediación sin decidir el Gate;
10. registrar APPROVED/REJECTED explícito;
11. cerrar sólo después de APPROVED;
12. exportar prediction;
13. ejecutar fb eval;
14. archivar evidencia del caso sin mezclarla con los demás runs.

## Interfaz interactiva común de HumanActor

En E1, E2 y E3 se utiliza el mismo menú opcional que en P0. Después de
que el runner por etapas publique S01, S02 o S07/S08 como `PENDING`, ejecutar:

    python scripts/review_core_v1_gate.py --run-id E1-FEATUREBENCH

Sustituir únicamente por `E2-FEATUREBENCH` o `E3-FEATUREBENCH`.
El script obtiene el `feature_id` del Run y el checkout objetivo del
`run-manifest.json`; para feedback S01/S02 utiliza el descriptor
sanitizado `evaluation/featurebench/<label>-task.json`. Requiere que
ese descriptor exista en el equipo de ejecución.

El menú lista las revisiones exactas y permite ver contenido, APPROVED,
REJECTED o feedback condicional. S01/S02 permiten una corrección opcional
del PIM; S07/S08 distingue ajustes con o sin cambio de código.
Todas las decisiones son confirmadas por HumanActor, realizadas por los
mismos scripts comunes y persistidas como eventos; no es un diálogo libre
con Codex y no constituye una nueva variable experimental.

Los comandos manuales siguientes son una alternativa para inspección o
recuperación, **no pasos adicionales** que deban ejecutarse tras una
decisión ya registrada mediante el menú.


## Comandos genéricos

Ejemplo para E1; E2/E3 sustituyen identificadores y rutas.

Sanitización:

    python scripts/sanitize_featurebench_task.py --input C:\ruta\e1-official-row.json --output evaluation\featurebench\e1-task.json --label E1 --dataset-version V1.1 --split full

Preflight:

    python scripts/preflight_core_v1_case.py --task evaluation\featurebench\e1-task.json --target-repo C:\ruta\mlflow-e1

S01:

    python scripts/run_core_v1_case.py s01 --run-id E1-FEATUREBENCH --feature-id E1 --task evaluation\featurebench\e1-task.json --target-repo C:\ruta\mlflow-e1

Si el S01 PENDING requiere feedback (no se ejecuta si los Artifacts
ya son aceptables):

    python scripts/record_gate_feedback.py --run-id E1-FEATUREBENCH --gate S01 --feedback "Ajustes de especificación" --human-actor-id TEAM-E1
    python scripts/remediate_core_v1_review.py --gate S01 --run-id E1-FEATUREBENCH --feature-id E1 --task evaluation\featurebench\e1-task.json --target-repo C:\ruta\mlflow-e1

Decisión S01 (sólo después de revisar las versiones finales):

    python scripts/record_gate_decision.py --run-id E1-FEATUREBENCH --gate S01 --decision APPROVED --human-actor-id TEAM-E1

S02:

    python scripts/run_core_v1_case.py s02 --run-id E1-FEATUREBENCH --feature-id E1 --task evaluation\featurebench\e1-task.json --target-repo C:\ruta\mlflow-e1

Si S02 PENDING requiere feedback:

    python scripts/record_gate_feedback.py --run-id E1-FEATUREBENCH --gate S02 --feedback "Ajustes del plan" --human-actor-id TEAM-E1
    python scripts/remediate_core_v1_review.py --gate S02 --run-id E1-FEATUREBENCH --feature-id E1 --task evaluation\featurebench\e1-task.json --target-repo C:\ruta\mlflow-e1

Decisión S02 (sólo después de revisar las versiones finales):

    python scripts/record_gate_decision.py --run-id E1-FEATUREBENCH --gate S02 --decision APPROVED --human-actor-id TEAM-E1

Estas dos revisiones son bloques PIM `opt`, una vez por Gate, no un
`loop`. Se usan sólo ante feedback humano auténtico. Se revisan los
ArtifactRefs actualizados antes de aprobar. REJECTED bloquea la
trayectoria normal.

Implementación/verificación:

    python scripts/run_core_v1_case.py candidate --run-id E1-FEATUREBENCH --feature-id E1 --task evaluation\featurebench\e1-task.json --target-repo C:\ruta\mlflow-e1 --max-cycles 4

Seguridad:

    python scripts/run_core_v1_case.py security --run-id E1-FEATUREBENCH --feature-id E1 --task evaluation\featurebench\e1-task.json --target-repo C:\ruta\mlflow-e1

Si se solicita remediación de seguridad:

    python scripts/record_gate_feedback.py --run-id E1-FEATUREBENCH --feedback "..." --human-actor-id TEAM-E1 --requires-implementation-change

    python scripts/remediate_core_v1_security.py --run-id E1-FEATUREBENCH --feature-id E1 --target-repo C:\ruta\mlflow-e1 --max-verification-cycles 4

Aprobación final:

    python scripts/record_gate_decision.py --run-id E1-FEATUREBENCH --gate "S07/S08" --decision APPROVED --human-actor-id TEAM-E1

Cierre:

    python scripts/finalize_core_v1_run.py --run-id E1-FEATUREBENCH

Prediction:

    python scripts/export_featurebench_prediction.py --run-id E1-FEATUREBENCH --task evaluation\featurebench\e1-task.json --target-repo C:\ruta\mlflow-e1 --output evaluation\featurebench\e1-prediction.jsonl

Oracle:

    python scripts/run_featurebench_eval.py --predictions evaluation\featurebench\e1-prediction.jsonl --split full --run-id E1-FEATUREBENCH

Archivado curado:

    python scripts/archive_core_v1_evidence.py --run-id E1-FEATUREBENCH --label E1 --prediction evaluation\featurebench\e1-prediction.jsonl --featurebench-eval evaluation\featurebench\e1-featurebench-eval-invocation.json

## Interpretación del Gate de seguridad — obligaciones v8

La auditoría puede descubrir y reportar vulnerabilidades críticas sin
afectar negativamente a CV05. S07/S08 se abre como PENDING para una
decisión humana sobre los hallazgos, con posibilidad de mitigación y
reauditoría mediante feedback. Sólo APPROVED o RUN_COMPLETED con
riesgos críticos explícitamente pendientes en las revisiones auditadas
activa CV05; REJECTED detiene la trayectoria normal. La política v8
no define aceptación excepcional de riesgos críticos.

## Restricción metodológica

Los resultados de P0 no se utilizan para seleccionar otra instancia E1–E3 ni
para modificar prompts, Skills, contratos o lógica del control plane con el
objetivo de mejorar FunctionalAdequacy.

Si P0 detecta una deficiencia puramente instrumental que impide medir una
obligación, cualquier corrección debe quedar documentada y el baseline debe
volver a congelarse antes del primer caso formal. Desde el comienzo de E1 no se
realizan ajustes específicos por resultado entre E1, E2 y E3.

ProcessConformance y FunctionalAdequacy se reportan siempre por separado.

La CLI `fb eval` escribe su reporte nativo (incluidos identificadores de tests
ocultos) en `.framework/runs/<run_id>/oracle/`, fuera del control de versiones.
La invocación conserva un resumen sanitizado con digest y referencia al reporte.
Un fallo funcional completo (FAIL) es evidencia; un error de ejecución del
evaluador o un reporte incompleto no se considera resultado válido.
El archivado curado incluye `functional-result.json`, pero nunca el reporte
nativo ni los identificadores ocultos de pruebas.

Archivar además la evidencia nativa (reportes con identificadores ocultos)
en almacenamiento cifrado y privado, fuera del repositorio:

    python scripts/archive_private_oracle.py --run-id E1-FEATUREBENCH --prediction evaluation\featurebench\e1-prediction.jsonl --featurebench-eval evaluation\featurebench\e1-featurebench-eval-invocation.json --destination D:\evidencia-privada-featurebench

No se acepta una evaluación que no corresponda al `ChangeSet` final
revisado por S07/S08 y aprobado por HumanActor. El resultado privado
queda disponible para verificar los digests sin publicar datos ocultos.

