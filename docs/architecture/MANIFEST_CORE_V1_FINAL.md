# MANIFEST — Core-V1 baseline canónico

## Precedencia normativa

1. `models/cim/goalModel_CIM_v4.txt` — CIM vigente.
2. `models/pim/PIM_Dominio_Core_V1_v5.mmd` — PIM de dominio FINAL/CANÓNICO.
3. `models/pim/PIM_Sequence_Core_V1_v5.mmd` — PIM de secuencia FINAL/CANÓNICO.
4. `models/psm/transformacion_PIM_PSM_Codex_Core_V1_frozen_v2.md` — transformación PIM→PSM Codex FROZEN/CANÓNICA.
5. `docs/architecture/serializacion_operacional_core_v1_frozen_v3.md` — serialización operacional FROZEN/CANÓNICA.
6. `docs/architecture/runtime_identity_manifest_core_v1_frozen_v3.md` — identidad runtime y RunManifest.
7. `evaluation/obligations/obligaciones_conformidad_core_v1_v8.md` — obligaciones FINAL/CANÓNICAS.
8. `docs/decisions/registro_decisiones_pre_repo_core_v1.md` — decisiones de diseño vigentes.
9. `docs/decisions/inventario_pre_repo_core_v1_v6.md` — inventario del baseline.
10. `evaluation/methodology/seleccion_metodologica_y_baseline_core_v1.md` — baseline metodológico/experimental.
11. `.framework/contracts.toml` — materialización PSM actual de IOContract y AccessPolicy.

## Aclaración normativa D19: cierre seguro

Solicitar S07/S08 con riesgo crítico documentado abre una revisión humana
`PENDING` y no constituye CV05. Se evalúa CV05 en
`GATE_DECIDED(S07/S08, APPROVED)` o `RUN_COMPLETED` usando la auditoría
aplicable a los Artifacts finales sometidos al Gate. Esta definición
v8 prevalece sobre la redacción histórica v7.

## Decisión crítica vigente

- Implementer: `READ/WRITE Codebase`, `CREATE ChangeSet`; `Codebase` pertenece también a su IOContract INPUT porque es consumido operacionalmente.
- Verifier: `READ Specification + Codebase + ChangeSet`, `CREATE/WRITE TestSuite`, `CREATE ExecutionTrace`, sin `WRITE Codebase`.
- `TestSuite` es un Artifact lógico distinto de `Codebase`.
- Verifier puede seleccionar pruebas existentes, crear pruebas, modificar pruebas previamente producidas por Verifier o combinar estas estrategias.
- Las escrituras del Verifier sobre pruebas no deben contaminar el `ChangeSet` del Implementer.
- El Handoff es una interacción semántica del framework correlacionada con el transporte runtime nativo; la evaluación permanece pasiva y no convierte desviaciones semánticas en runtime guards.

## Versiones históricas

CIM v3, PIM v4, PSM v1, serialización v1/v2, RunManifest v1/v2,
inventario v4/v5 y obligaciones v6/v7 se conservan sólo como trazabilidad
histórica. La aclaración de CV05 se incorpora antes de P0 sin cambiar
PIM v5 ni la trayectoria de remediación D05. No prevalecen sobre este baseline cuando exista contradicción.
