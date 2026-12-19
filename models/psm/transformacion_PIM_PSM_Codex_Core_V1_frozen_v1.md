# Transformación PIM → PSM Codex — Core-V1 (baseline congelado)

## Principio

La transformación no exige una relación archivo-a-clase. Cada concepto PIM se materializa mediante el mecanismo mínimo de Codex y/o del workspace que preserve su semántica y trazabilidad.

| Concepto PIM | Materialización PSM Codex Core-V1 | Naturaleza | Decisión |
|---|---|---|---|
| `HumanActor` | Equipo de Desarrollo interactuando con el thread principal | Externo a Codex / runtime | Congelada |
| `Agent` | Thread runtime de Codex. El thread principal materializa al Orchestrator; cada subagent thread materializa una instancia especializada | Nativa Codex | Congelada |
| `RoleProfile` | Orchestrator: instrucciones persistentes del thread principal (`AGENTS.md` + bootstrap del framework). Roles especializados: `.codex/agents/<role>.toml` | Nativa Codex + configuración de repo | Congelada |
| `Capability` | Responsabilidad declarada en `developer_instructions`, soportada por Skills y por la superficie efectiva de tools | Binding PSM compuesto | Congelada |
| `ProceduralMemory` | Skill versionada (`SKILL.md` + recursos/scripts opcionales) cuando existe un procedimiento reutilizable; procedimientos triviales permanecen en `developer_instructions` | Nativa Codex / Agent Skills | Congelada |
| `SemanticMemory` | No se materializa como subsistema persistente en Core-V1. Puede incorporarse en una versión posterior como fuente recuperable de Context | Diferida | Congelada como fuera de alcance Core-V1 |
| `EpisodicMemory` | No se consolida como memoria persistente en Core-V1. `ExecutionTrace` no se identifica con EpisodicMemory | Diferida | Congelada como fuera de alcance Core-V1 |
| `IOContract` + `IOContractEntry` | `.framework/contracts.toml`: allowlists `INPUT` / `OUTPUT` por `RoleProfile` y `ArtifactSubtype` | Convención del framework | Congelada |
| `AccessPolicy` + `AccessRule` | Declaración en `contracts.toml` + restricciones de instrucciones + sandbox/permisos nativos cuando permitan enforcement real | Convención + Codex nativo, enforcement parcial | Congelada |
| `Handoff` | Envelope semántico estructurado + correlación con interacción runtime de subagents (`collabToolCall`/threads cuando exista evidencia) | Framework + Codex nativo | Congelada |
| `HandoffIntent` | `DELEGATE_TASK`, `PROVIDE_RESULT`, `PROVIDE_FEEDBACK`, `REQUEST_INFO` | Convención del framework | Congelada |
| `HandoffStatus` | Estado persistido del envelope/eventos: `PENDING`, `ACCEPTED`, `REJECTED`, `COMPLETED`, `FAILED` | Convención del framework | Congelada |
| `Context` | Objeto estructurado asociado opcionalmente al Handoff. El Agent productor selecciona semánticamente `summary` y `source_refs`; `make_context()` sólo estructura/valida | Framework | Congelada |
| `ContextSource` | Referencia resoluble a `Artifact`, `SemanticMemory` o `EpisodicMemory`; en Core-V1 normalmente Artifact refs | Framework | Congelada |
| `Artifact` | Registro lógico `artifact_id + artifact_type + revision + ref + digest + logical_producer` | Framework | Congelada |
| `Specification` | Documento/anchor versionado de especificación | Workspace | Congelada |
| `TaskList` | Artifact lógico; puede compartir representación física/anchor con Specification | Workspace | Congelada |
| `Codebase` | `(repository, baseSHA)` | Git | Congelada |
| `SystemMap` | Documento estructural descriptivo producido por Explorer | Workspace | Congelada |
| `TechnicalPlan` | Documento de planificación producido por Architect | Workspace | Congelada |
| `ChangeSet` | Delta reconstruible respecto de `baseSHA`; patch/rango/ref Git inmutable al publicarse | Git + framework | Congelada |
| `TestSuite` | Referencia lógica a las pruebas ejecutables asociadas a la candidata | Workspace/repositorio | Congelada |
| `ExecutionTrace` | Artifact de evidencia observable: comandos/resultados/tests/errores/refs; nunca razonamiento privado | Framework | Congelada |
| `SecurityReport` | Documento de auditoría producido/revisado por SecurityAuditor | Workspace | Congelada |
| `Gate` | Registro estructurado + interacción directa `Orchestrator ↔ HumanActor`; no existe `GateAdapter` autónomo | Framework + interacción humana | Congelada |
| `GateStatus` | `PENDING`, `APPROVED`, `REJECTED` | Framework | Congelada |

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
Implementer → Verifier
Verifier PASS → SecurityAuditor
SecurityAuditor → Revised SecurityReport
Orchestrator → HumanActor
```

La remediación se repite sólo por decisión humana mientras el Gate permanece `PENDING`.

## Nota de plataforma

Codex posee agentes built-in (`default`, `worker`, `explorer`), pero Core-V1 utiliza RoleProfiles propios para los roles del framework, de forma que las instrucciones y responsabilidades queden versionadas y reproducibles. Las Skills y custom agents son mecanismos de plataforma; no se elevan a clases nuevas del PIM.