# Inventario previo a creación del repositorio — Core-V1 v6

Los ítems de pendientes P1–P5 consignan la fotografía histórica del diseño
pre-repositorio; para el estado ejecutable actual prevalece
`docs/architecture/STATUS_CORE_V1.md`. Esta edición actualiza
únicamente la referencia normativa a v8 y el RunManifest frozen v3.

## 1. Baseline ya cerrado

### Modelos
- [x] CIM vigente como fuente de necesidades/roles.
- [x] PIM de dominio Core-V1 v5.
- [x] PIM de secuencia Core-V1 v5.
- [x] Tabla PIM -> PSM Codex frozen v2.

### Protocolo
- [x] HandoffIntent.
- [x] HandoffStatus.
- [x] Context opcional.
- [x] Gate separado de Handoff.
- [x] S01, S02, S07/S08.
- [x] Gate PENDING/APPROVED/REJECTED.
- [x] Remediación de seguridad gobernada por S07/S08.
- [x] Rechazo bloquea trayectoria normal.

### Agentes
- [x] RoleProfiles Core-V1.
- [x] Responsabilidades y límites por rol.
- [x] Skills Core-V1.
- [x] Separación RoleProfile / Skill / Tool binding.

### Artifacts
- [x] Codebase = repository + baseSHA.
- [x] ChangeSet como delta reconstruible.
- [x] Regla de revision.
- [x] ArtifactRegistry como responsabilidad operacional.
- [x] TestSuite como Artifact lógico distinto de Codebase y producido por Verifier.
- [x] Verifier puede seleccionar pruebas existentes y crear/modificar pruebas de verificación.
- [x] Implementer produce ChangeSet y no posee CREATE/WRITE sobre TestSuite.
- [x] Workspace de verificación separado del delta reconstruible del Implementer.
- [x] ExecutionTrace sin private CoT.

### Serialización
- [x] Handoff.
- [x] Context.
- [x] Artifact / ArtifactRef.
- [x] Gate.
- [x] ThreadBindingRegistry.
- [x] Run manifest conceptual.

### Evaluación
- [x] Cinco dimensiones de conformidad.
- [x] C_contract y su unidad.
- [x] Separación PSM operacional / instrumentación.
- [x] Separación raw telemetry / framework events.
- [x] HANDOFF_STATUS_CHANGED, AGENT_BOUND, GATE_REVIEW_UPDATED.
- [x] Obligaciones de conformidad Core-V1 v8 (aclaración de CV05).

## 2. Pendientes antes de crear el repositorio

### P1 — Catálogo completo de eventos normalizados
Falta congelar:
- lista final de eventos runtime normalizados;
- lista final de eventos semánticos;
- campos mínimos de cada evento;
- campo que distingue capa;
- reglas de correlation/evidence refs.

### P2 — EventNormalizer
Falta formalizar:
- mapping raw Codex -> evento normalizado;
- qué campos se conservan;
- qué NO se infiere;
- tratamiento de eventos desconocidos/errores.

### P3 — ConformanceAnalyzer
Falta formalizar:
- una regla ejecutable por obligación;
- evidencia requerida;
- SATISFIED;
- VIOLATED;
- NOT_OBSERVABLE;
- NOT_APPLICABLE;
- violaciones críticas sincronizadas con secuencia v5.

### P4 — contracts.toml y AccessPolicy finales
Falta:
- IOContract final por RoleProfile;
- AccessPolicy declarativa final;
- comprobar alineación con secuencia v5 y RoleProfiles frozen;
- distinguir enforcement real vs declaración.

### P5 — Configuración exacta del Pilot
Falta congelar/documentar:
- tarea FeatureBench exacta;
- base commit;
- oracle/evaluator;
- modelo;
- reasoning effort;
- sandbox;
- versión Codex;
- criterio de salida del Pilot.

## 3. Elementos que pueden esperar hasta empezar la construcción

- JSON Schema físicos.
- implementación Python de models/validators.
- App Server client.
- ArtifactRegistry físico.
- TraceCollector.
- EventNormalizer code.
- ConformanceAnalyzer code.
- fixtures sintéticos ejecutables.
- README final.
- diagramas PSM renderizados.
- Pilot real.

## 4. Condición mínima para levantar el repo

Se considera suficientemente cerrado el diseño cuando estén congelados:

- PIM dominio
- PIM secuencia
- PIM -> PSM
- RoleProfiles/Skills
- contracts
- serialización
- event vocabulary
- EventNormalizer rules
- ConformanceAnalyzer rules
- run manifest
- configuración del Pilot

Actualmente faltan principalmente:
1. catálogo final de eventos;
2. reglas EventNormalizer;
3. reglas ConformanceAnalyzer;
4. contracts.toml / AccessPolicy final;
5. configuración exacta del Pilot.

## Actualización v5 — verificación independiente

El baseline v5 reemplaza la semántica heredada donde Implementer publicaba `ChangeSet + TestSuite`.

Semántica vigente:

```text
Implementer
  WRITE Codebase
  CREATE ChangeSet

Verifier
  READ Specification + Codebase + ChangeSet
  CREATE/WRITE TestSuite
  CREATE ExecutionTrace
  NO WRITE Codebase
```

La TestSuite puede contener pruebas existentes seleccionadas, pruebas creadas por Verifier, pruebas modificadas por Verifier o una combinación. Su revisión se mantiene separada de la revisión de ChangeSet.
