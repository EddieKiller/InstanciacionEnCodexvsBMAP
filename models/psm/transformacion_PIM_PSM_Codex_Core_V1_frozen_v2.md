# Transformación PIM → PSM Codex — Core-V1
## Baseline v2 — verificación independiente

## Principio

La transformación no exige una relación archivo-a-clase. Cada concepto PIM se materializa mediante el mecanismo mínimo de Codex y/o del workspace que preserve su semántica y trazabilidad.

| Concepto PIM | Materialización PSM Codex Core-V1 | Naturaleza | Decisión |
|---|---|---|---|
| `HumanActor` | Equipo de Desarrollo interactuando con el thread principal | Externo a Codex / runtime | Congelada |
| `Agent` | Thread runtime de Codex. El thread principal materializa al Orchestrator; cada subagent thread materializa una instancia especializada | Nativa Codex | Congelada |
| `RoleProfile` | Orchestrator: instrucciones persistentes del thread principal (`AGENTS.md` + bootstrap). Roles especializados: `.codex/agents/<role>.toml` | Nativa Codex + configuración | Congelada |
| `Capability` | Responsabilidad declarada en `developer_instructions`, soportada por Skills y por la superficie efectiva de tools | Binding PSM compuesto | Congelada |
| `ProceduralMemory` | Skill versionada (`SKILL.md` + recursos/scripts opcionales) cuando existe un procedimiento reutilizable | Nativa Codex / Agent Skills | Congelada |
| `SemanticMemory` | No se materializa como subsistema persistente en Core-V1 | Diferida | Fuera de alcance Core-V1 |
| `EpisodicMemory` | No se consolida como memoria persistente; `ExecutionTrace` no se identifica con EpisodicMemory | Diferida | Fuera de alcance Core-V1 |
| `IOContract` + `IOContractEntry` | `.framework/contracts.toml`: allowlists INPUT/OUTPUT por RoleProfile y ArtifactSubtype | Convención framework | Congelada |
| `AccessPolicy` + `AccessRule` | `contracts.toml` + instrucciones + sandbox/permisos nativos cuando permitan enforcement real | Convención + Codex nativo | Enforcement parcial |
| `Handoff` | Envelope semántico estructurado + correlación con interacción runtime de subagents | Framework + Codex | Congelada |
| `HandoffIntent` | `DELEGATE_TASK`, `PROVIDE_RESULT`, `PROVIDE_FEEDBACK`, `REQUEST_INFO` | Convención framework | Congelada |
| `HandoffStatus` | `PENDING`, `ACCEPTED`, `REJECTED`, `COMPLETED`, `FAILED` | Convención framework | Congelada |
| `Context` | Objeto opcional asociado al Handoff con `summary` y `source_refs` | Framework | Congelada |
| `ContextSource` | Referencia resoluble a Artifact, SemanticMemory o EpisodicMemory | Framework | Congelada |
| `Artifact` | Registro lógico `artifact_id + artifact_type + revision + ref + digest + logical_producer` | Framework | Congelada |
| `Specification` | Documento/anchor versionado de especificación | Workspace | Congelada |
| `TaskList` | Artifact lógico; puede compartir representación física con Specification | Workspace | Congelada |
| `Codebase` | `(repository, baseSHA)` | Git | Congelada |
| `SystemMap` | Documento estructural descriptivo producido por Explorer | Workspace | Congelada |
| `TechnicalPlan` | Documento de planificación producido por Architect | Workspace | Congelada |
| `ChangeSet` | Delta reconstruible producido por Implementer respecto de `baseSHA`; patch/rango/ref Git inmutable al publicarse | Git + framework | Congelada |
| `TestSuite` | Artifact lógico producido por Verifier que identifica el conjunto concreto de pruebas utilizado para una verificación; puede seleccionar pruebas existentes y/o contener pruebas creadas o modificadas por Verifier | Verification workspace + framework | Congelada |
| `ExecutionTrace` | Evidencia observable producida por Verifier: comandos/resultados/tests/errores/refs; nunca razonamiento privado | Framework | Congelada |
| `SecurityReport` | Documento de auditoría producido/revisado por SecurityAuditor | Workspace | Congelada |
| `Gate` | Registro estructurado + interacción directa Orchestrator ↔ HumanActor | Framework + interacción humana | Congelada |
| `GateStatus` | `PENDING`, `APPROVED`, `REJECTED` | Framework | Congelada |

## Separación Implementer / Verifier

La candidata de producción y la evidencia de verificación poseen productores y superficies distintas:

```text
Implementer
    └── WRITE Codebase
    └── CREATE ChangeSet

Verifier
    └── READ Specification
    └── READ Codebase
    └── READ ChangeSet
    └── READ TestSuite previa cuando exista
    └── CREATE/WRITE TestSuite
    └── CREATE ExecutionTrace
    └── no WRITE Codebase
```

La creación o modificación de pruebas por Verifier no convierte esas pruebas en parte del `ChangeSet` del Implementer.

## Regla de composición de TestSuite

[
TestSuite_r =
SelectedExistingTests
cup
VerifierCreatedTests
cup
VerifierModifiedTests
]

Una `TestSuite` puede contener sólo pruebas existentes seleccionadas, sólo pruebas creadas/modificadas por Verifier, o una combinación.

Seleccionar o ejecutar nuevamente exactamente la misma suite no genera por sí solo una nueva revisión. Una modificación material de la composición o contenido seguida de publicación sí incrementa la revisión lógica.

## Workspace de verificación

Para preservar atribución y reconstructibilidad:

[
CandidateState_r = baseSHA + ChangeSet_r
]

[
VerificationState_r = CandidateState_r + TestSuite_r
]

El PSM debe evitar que las escrituras de pruebas del Verifier contaminen el delta reconstruible del Implementer. La materialización recomendada es un verification workspace/overlay/worktree derivado de la candidata exacta.

Las pruebas existentes seleccionadas pueden residir físicamente en el mismo repositorio que el Codebase. Su inclusión en una `TestSuite` es una referencia lógica/versionada y no implica que el Verifier haya producido originalmente esos archivos.

## Flujo funcional

```text
Architect
→ Implementer
→ ChangeSet

Implementer
→ Verifier
  Specification + ChangeSet

Verifier
→ deriva alcance de verificación
→ selecciona/crea/modifica pruebas
→ publica TestSuite
→ ejecuta TestSuite contra ChangeSet exacto
→ publica ExecutionTrace
```

Si falla:

```text
Verifier
→ Implementer: ExecutionTrace + verification result
→ Implementer: Revised ChangeSet
→ Verifier: re-evalúa/reutiliza/modifica TestSuite
→ nueva verificación
```

Si pasa:

```text
Verifier
→ SecurityAuditor:
  ChangeSet + TestSuite + ExecutionTrace
```

## Regla específica de S07/S08

La auditoría inicial no activa remediación autónoma:

```text
Verifier PASS
→ SecurityAuditor
→ SecurityReport
→ Orchestrator
→ HumanActor / S07-S08
```

Si HumanActor solicita cambios:

```text
S07/S08 permanece PENDING
HumanActor → Orchestrator → SecurityAuditor
SecurityAuditor → Implementer
Implementer → Revised ChangeSet
Verifier → TestSuite + ExecutionTrace + PASS
SecurityAuditor → Revised SecurityReport
Orchestrator → HumanActor
```

## Nota de plataforma

Codex posee agentes built-in, pero Core-V1 utiliza RoleProfiles propios para que responsabilidades e instrucciones queden versionadas y reproducibles. Skills y tools son mecanismos de plataforma; no se elevan a clases nuevas del PIM.

La ejecución de pruebas se materializa como una Capability del Verifier soportada por Skill + tools. No se agrega `EXECUTE` a `AccessOperation`: `READ/CREATE/WRITE` describen acceso a Artifacts, mientras la ejecución es comportamiento operacional.
