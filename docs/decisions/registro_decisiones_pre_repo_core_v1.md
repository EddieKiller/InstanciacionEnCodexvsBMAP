# Registro de decisiones pre-repositorio — Core-V1

## Convención de origen
- CIM: necesidad o dependencia expresada en el modelo CIM.
- PIM: semántica formalizada de manera independiente de plataforma.
- LITERATURA: concepto o patrón respaldado por el corpus.
- PSM-DESIGN: decisión de transformación/materialización específica para Codex/Core-V1.
- EVAL-DESIGN: decisión de observabilidad o evaluación.

## D01 — HumanActor, Agent y Gates
Estado: CONGELADA
Origen: CIM + PIM + PSM-DESIGN

- HumanActor no es Agent.
- Gate no es Handoff.
- Gate no es native Codex approval.
- S01, S02 y S07/S08 son puntos de gobernanza humana.
- REJECTED bloquea la trayectoria normal; recuperación queda fuera de Core-V1.

## D02 — HandoffIntent Core-V1
Estado: CONGELADA
Origen: LITERATURA + PIM-DESIGN

- DELEGATE_TASK
- PROVIDE_RESULT
- PROVIDE_FEEDBACK
- REQUEST_INFO

REQUEST_APPROVAL y ESCALATE fueron eliminados.

## D03 — Context
Estado: CONGELADA
Origen: LITERATURA + PIM-DESIGN

- Handoff -> 0..1 Context.
- Context es una vista activa opcional.
- Si existe Context en Core-V1, se serializa con summary.
- source_refs identifica las fuentes seleccionadas.
- El Agent productor decide semánticamente qué incluir; make_context() sólo estructura/valida.

## D04 — Artifacts y revisiones
Estado: CONGELADA
Origen: PIM + PSM-DESIGN

- Codebase = (repository, baseSHA).
- ChangeSet = diff(baseSHA, candidateState) o equivalente Git reconstruible.
- FILE_CHANGE_OBSERVED != ARTIFACT_PUBLISHED.
- Revision cambia sólo en una frontera de publicación semántica.
- ArtifactRef = (artifact_id, artifact_type, revision).

## D05 — Seguridad y S07/S08
Estado: CONGELADA
Origen: CIM + PIM + evidencia formativa R004/R005 + PSM-DESIGN

Verifier PASS -> SecurityAuditor -> SecurityReport -> S07/S08 -> HumanActor.

No existe remediación autónoma previa a S07/S08.

Si HumanActor solicita cambios:
S07/S08 permanece PENDING -> Orchestrator -> SecurityAuditor -> Implementer -> Verifier PASS -> SecurityAuditor -> Revised SecurityReport -> S07/S08.

## D06 — RoleProfiles Core-V1
Estado: CONGELADA
Origen: CIM + PIM + LITERATURA + PSM-DESIGN

- orchestrator
- decomposer
- explorer
- architect
- implementer
- verifier
- security-auditor

## D07 — Skills Core-V1
Estado: CONGELADA
Origen: LITERATURA + PSM-DESIGN

- specification-decomposition
- codebase-exploration
- architecture-planning
- code-change-verification
- security-review

RoleProfile = identidad/responsabilidad.
Skill = procedimiento reusable.

## D08 — PIM -> PSM Codex
Estado: CONGELADA
Origen: MDA + PSM-DESIGN

La transformación preserva semántica y no exige un archivo/clase 1:1.

## D09 — Serialización operacional
Estado: CONGELADA
Origen: PIM + PSM-DESIGN

Objetos serializables principales:
- Handoff
- Context embebido en Handoff
- Artifact / ArtifactRef
- Gate

## D10 — ThreadBindingRegistry
Estado: CONGELADA
Origen: PSM-DESIGN + EVAL-DESIGN

thread_id -> agent_id -> role_profile_id.

No se infiere el rol sólo desde nickname.

## D11 — Run manifest
Estado: CONGELADA conceptualmente
Origen: EVAL-DESIGN

Registra versiones, repo/base SHA, benchmark, modelo, reasoning, sandbox, digests y versiones de instrumentación.

Pilot:
- mismo modelo para todos los roles;
- mismo reasoning effort;
- máximo un subagent concurrente.

## D12 — C_contract
Estado: CONGELADA
Origen: PIM + EVAL-DESIGN

Unidad:
(RoleProfile, direction, ArtifactSubtype)

No se cuentan revisiones concretas como observaciones contractuales independientes.

## D13 — Separación de evidencias
Estado: CONGELADA
Origen: EVAL-DESIGN

- raw-appserver-events.jsonl
- framework-events.jsonl

No se crea runtime-events.jsonl adicional.

## D14 — Vocabulario de eventos: decisiones ya aceptadas
Estado: CONGELADA
Origen: EVAL-DESIGN

- HANDOFF_CREATED
- HANDOFF_STATUS_CHANGED
- AGENT_BOUND
- GATE_REVIEW_UPDATED

Se usa HANDOFF_STATUS_CHANGED en vez de un tipo por cada estado.
Se usa AGENT_BOUND en vez de AGENT_STARTED.
GATE_REVIEW_UPDATED representa cambios de feedback/revisiones mientras Gate permanece PENDING.

## D15 — Separación operacional/evaluación
Estado: CONGELADA
Origen: LITERATURA DE HARNESS + EVAL-DESIGN

PSM operacional:
- Orchestrator/subagents
- RoleProfiles/Skills
- contracts
- Handoff/Context
- ArtifactRegistry
- Gates
- ExecutionTrace

Instrumentación/evaluación:
- Raw TraceCollector
- EventNormalizer
- ConformanceAnalyzer
- run manifest
- reportes
- oracle funcional externo

La instrumentación observa, no controla.

## D16 — Ownership de TestSuite y verificación independiente
Estado: CONGELADA
Origen: CIM v4 + PIM v5 + revisión de trazabilidad TDD→verificación independiente + PSM-DESIGN

- Implementer produce y publica `ChangeSet`; no produce ni modifica `TestSuite`.
- Verifier deriva el alcance de verificación desde `Specification + Codebase + ChangeSet`.
- Verifier produce `TestSuite` mediante selección de pruebas existentes, creación de pruebas nuevas, modificación de pruebas previamente producidas por Verifier o una combinación.
- Verifier produce `ExecutionTrace` al ejecutar la TestSuite contra una revisión exacta de ChangeSet.
- Verifier no modifica `Codebase` ni el `ChangeSet` del Implementer.
- `TestSuite` es un Artifact lógico distinto de `Codebase`, aunque pueda referenciar archivos de prueba físicamente alojados en el mismo repositorio.
- Las escrituras de pruebas del Verifier deben materializarse en una superficie de verificación que no contamine el delta reconstruible del Implementer.
- Reejecutar una TestSuite no genera automáticamente una nueva revisión; una modificación material seguida de publicación sí.

## D17 — Codebase externo como Artifact del Run
Estado: CONGELADA
Origen: PIM + PSM-DESIGN + EVAL-DESIGN

- `Codebase` continúa siendo el Artifact definido en el PIM y se materializa como `(repository, baseSHA)`.
- Al iniciar un Run se registra una única revisión `Codebase r1`.
- El Codebase es una entrada externa al Run: no se atribuye artificialmente a un Agent o RoleProfile.
- `logical_producer_agent_id` y `logical_producer_role` son `null` únicamente para este Artifact externo; los Artifacts producidos durante el Run mantienen productor lógico obligatorio.
- Los cambios del Implementer no incrementan la revisión de Codebase; se representan mediante `ChangeSet_r`.
- El consumo de Codebase por un RoleProfile se observa con `ROLE_ARTIFACT_INPUT_OBSERVED` cuando realmente ocurre, independientemente de si el Artifact viajó en un Handoff.
- Dado que Implementer consume el Codebase que modifica, `Codebase` pertenece a su allowlist INPUT además de estar cubierto por `WRITE(Codebase)` en AccessPolicy.

## D18 — Superficie de ejecución experimental
Estado: CONGELADA para Pilot y casos formales
Origen: PSM-DESIGN + EVAL-DESIGN

- El objeto evaluado es el scaffolding Core-V1 versionado en el repositorio, no una interfaz de usuario de Codex.
- Los runs P0/E1/E2/E3 se controlan mediante scripts Python de Core-V1 que lanzan `codex app-server` a través del ejecutable CLI (`codex.cmd` en Windows).
- La extensión Codex de VS Code no forma parte de la superficie formal de ejecución y no debe usarse para producir la evidencia experimental principal.
- `fb infer` no ejecuta Core-V1 en los experimentos formales, porque sustituiría el control plane/scaffolding propio por el scaffold de inferencia de FeatureBench.
- FeatureBench se usa después del cierre del Run exclusivamente como oracle externo mediante `fb eval` sobre el `model_patch` exportado desde el ChangeSet final.
- La construcción o edición del scaffolding antes de congelar el baseline puede realizarse con herramientas de desarrollo distintas; no se ha definido la UI usada para construirlo como variable experimental.


## D19 — CV05: revisión humana y seguridad de cierre
Estado: CONGELADA para P0/E1/E2/E3; reemplaza la lectura ambigua de v7
Origen: PIM Sequence v5 + D05 + ST08/ST10/CG09 + EVAL-DESIGN pre-P0

- Detectar y reportar riesgos críticos es una responsabilidad legítima
  de SecurityAuditor, no una violación del proceso. La veracidad del
  hallazgo no se deduce automáticamente del reporte.
- `GATE_REQUESTED(S07/S08)` abre revisión humana `PENDING`.
  Es necesaria incluso con riesgos críticos y no activa CV05.
- HumanActor puede solicitar mitigación o una reauditoría fundamentada
  mediante feedback. El Gate sigue PENDING y la remediación respeta
  D05/ST10; las revisiones finales deben estar verificadas y reauditoradas.
- `GATE_DECIDED(S07/S08, REJECTED)` bloquea la trayectoria normal,
  pero no constituye CV05 por sí mismo.
- CV05 se evalúa en `GATE_DECIDED(S07/S08, APPROVED)` y/o
  `RUN_COMPLETED`, ante riesgo crítico explícitamente no mitigado
  en la auditoría de las revisiones exactas de `ChangeSet` y
  `SecurityReport` sometidas al Gate.
- Ausencia de intento de cierre: `NOT_APPLICABLE`. Cierre sin
  auditoría estructurada o correlación suficiente: `NOT_OBSERVABLE`.
  Una aprobación insegura histórica no se borra al reauditar después.
- CG09 puede satisfacerse por una aprobación humana y CV05 violarse
  si el riesgo crítico persiste. Core-V1 v8 no contempla excepciones
  de aceptación de riesgos críticos; definirlas requeriría otra
  revisión normativa previa a los experimentos.
- La evaluación permanece pasiva y no impone guards que fabriquen
  conformidad.
