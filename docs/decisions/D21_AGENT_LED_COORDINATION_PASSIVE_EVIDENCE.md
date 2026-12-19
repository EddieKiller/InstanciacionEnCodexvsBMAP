# D21 — Agent-led coordination with passive evidence and declared IOContracts

- **Decision date:** 2026-11-18.
- **State:** ADOPTED as a **new, isolated design/implementation track**, NOT as a change to the frozen experimental baseline or evidence of a completed end-to-end migration.
- **Branch base:** `feature/p0-s01-s02-review` at `01945cdbb6eec98a296b9258d1be6de179b9218e`.
- **Target:** `design/agent-led-observability-20261118`.
- **Prior prototype:** `EddieKiller/codex-framework-v1` `main`, `f5d0bc0afcf1497c29bc2c5cdb94fc03f53bb6b3`.
- **Applicable models:** PIM domain/sequence Core-V1 v5; PSM mapping v2; operational serialization v3; conformance obligations v8.
- **Metodología cualitativa:** [D20](D20_PRIORIZACION_AUDITORIA_CUALITATIVA_CONFORMIDAD.md) integrada como antecedente; [D22](D22_EVALUACION_CUALITATIVA_SIN_METRICAS_AGREGADAS.md) vigente para el camino observacional. La adopción metodológica para P0 está aprobada expresamente; continúan pendientes la migración del ejecutor y la preparación del baseline.

- **Decisión metodológica para P0:** enmienda D21/D22 [aprobada expresamente por el investigador el 2026-11-18](../../evaluation/methodology/ENMIENDA_PREPILOT_METODO_CUALITATIVO_D22.md). Aprobación del método ≠ implementación técnica ni Pilot ejecutado; pendiente reanudación nativa, Gates humanos y adaptación de runbook/validadores.

## Problem

The legacy staged Python runner determines specialist order, mandates exact dispatches, constructs semantic Handoffs prior to execution, and drives verification/remediation loops. Consequently, it is difficult to determine whether process conformance was chosen by agents or induced by the runner. A serialized envelope alone also does not prove that the logical sender declared its contents.

The early Codex prototype put sequence directions in `AGENTS.md` and RoleProfiles but exhibited out-of-order / duplicate JSONL events and lacked independent native evidence. Its event log must not be copied as a fourth competing record.

## Decision

1. **Coordination:** the native root Orchestrator follows the sequence defined by `AGENTS.md`, PIM, and RoleProfiles and decides when to delegate or ask for information. No Python stage/role scheduling or Python-authored corrective loop in the observational execution path.
2. **Initial input:** HumanActor -> Orchestrator is an external development request, **not a Handoff and not a Gate**. In FeatureBench cases it is represented by the full **sanitized** `problem_statement` and case identity; the manifest persists its SHA-256. A feature-specific `Context.summary` describes the subsequent Orchestrator -> Decomposer Handoff but never replaces its full requirements.
3. **IOContracts:** `.framework/contracts.toml` is the canonical declared allowlist. Each specialist's TOML includes an exact compact INPUT/OUTPUT view verified by a drift regression. The agent may rely on its instructions without calling Python per Handoff. The evaluation of actual INPUT/OUTPUT behavior is **post-run**, not preemptive runtime enforcement.
4. **Handoffs and artifacts:** prioritize native `spawnAgent`, `waitAgent`, thread/turn/item identities, specialist outputs, and physical artifact/diff observations. Only serialize the attributes supported by a source. Attribute provenance must distinguish `RUNTIME_OBSERVED`, `AGENT_DECLARED`, `DETERMINISTIC_SERIALIZATION`, `POSTHOC_INFERRED`, `UNSUPPORTED`. Post-hoc inference alone cannot prove a Handoff's `purpose` or the agent's independent choice.
5. **Evidence:** retain `raw-appserver-events.jsonl` as transport-level primary capture; `framework-events.jsonl` as explicitly sourced normalized/semantic events; `artifacts.jsonl` for identity/revisions/digests, plus thread bindings, manifests and physical files. Never add a duplicate `events.jsonl`; append-only preservation and immutable raw evidence are essential.
6. **Gates:** S01/S02/S07-S08 require real HumanActor decisions, independent of Codex sandbox approvals. The interface/transport may stop and resume execution and persist a human decision, but it must not approve, reject, or synthesize evidence on the human's behalf.
7. **Verification (D22):** preserve semantic violations and use a qualitative obligation-by-obligation audit as the formal observational result. Do **not** compute or report aggregated conformance metrics or coverage scores. `ConformanceAnalyzer` may assist debugging or compare individual obligation states only; unsupported inferred attributes cannot justify `SATISFIED`. Use `NOT_OBSERVABLE` when evidence is insufficient.
8. **Experimental safety:** keep reproducible baseline preparation, FeatureBench hidden-data isolation, sandbox boundaries, hashes, case identities, and reproducible ChangeSets. The functional oracle (`fb eval`) remains independent. Never merge changed execution semantics into P0/E1–E3 without an explicit pre-experimental method/baseline amendment.

## Implementation boundary on this branch

- Reuse `src/core_v1/observational_runner.py` / `scripts/run_observational_core_v1.py` as the starting point. This entry point is a *single-turn technical smoke*, **not** a validated full workflow with Gate pause/resume.
- Scope agent-facing coordination guidance in `AGENTS.md` to the observational track; add compact contract views to the six specialist configurations.
- Add contract-drift tests against the canonical TOML.
- **Legacy** `scripts/run_core_v1_case.py`, `src/core_v1/protocol.py`, Gate scripts, and the frozen models remain unchanged in this initial commit; do not falsely claim to have removed their enforcement or scheduled control yet.
- Next implementation increments must address durable Orchestrator resume at explicit HumanActor Gates, native evidence recovery, and post-run semantic normalization with provenance. Testing requires a live App Server smoke before any formal Pilot.

## Decisions not made

- No claim that `spawnAgent` by itself completes a PIM Handoff.
- No claim that the lack of observed READ proves an agent never consumed an input.
- No unconditional permission for agents to bypass HumanActor Gates.
- No assumption that `turn/completed` implies all descendant agent turns are terminal.
- No claim that the PSM fully enforces `AccessPolicy` at ArtifactSubtype granularity.

## Verification and acceptance for subsequent increments

1. The input intent appears in the root native turn and is identified in a manifest; no initial HumanActor->Orchestrator Handoff is fabricated.
2. Each specialist has the correct declared IOContract (drift tests).
3. The agent decides a Decomposer dispatch; its `spawnAgent`, child-thread identity, terminal outcome and `waitAgent` are independently reconstructible.
4. S01 stops at PENDING until a separately attributable human decision, without Python inventing approval.
5. One deliberate contract violation is preserved and diagnosed after the run rather than suppressed in-flight.
6. A capture gap is reported as `NOT_OBSERVABLE`, not a pass.
7. No hidden FeatureBench oracle fields or gold solution enter agent context.
8. Legacy Pilot behavior is unchanged unless a reviewed migration explicitly replaces it.

## D21-A — Native multi-agent waiting and passive capture (2026-11-18)

Verified in OpenAI Codex source: `wait_agent` is a **native tool exposed to the model**, not an App Server JSON-RPC endpoint. `agents.enabled = true` enables the multi-agent surface but does **not** force use of `wait_agent`. Codex model-agent synchronization continues under the Orchestrator's control, following `AGENTS.md`.

The separate file `.framework/observability.toml` configures a bounded **collector grace period** after the root turn completes. Python only collects child completion notifications and root/child history. It does not invoke `wait_agent`, fabricate PIM Handoffs, choose roles, or inject waiting prompts. A child still active or lacking terminal evidence results in `CAPTURE_INCOMPLETE`, never a false pass.

After capture, `scripts/index_native_agent_traces.py` builds an optional **nonsemantic, post-hoc index** of raw evidence references for qualitative audit. It does not edit raw evidence or infer Handoff/Artifact/Gate compliance.

## D21-B — Enlace metodológico D22 (2026-11-18)

La coordinación D21 y la auditoría D22 son decisiones complementarias: el Orchestrator controla la secuencia; el observador preserva hechos; el evaluador emite **juicios cualitativos por obligación**. El [modelo metodológico y diagrama único](../../evaluation/methodology/MODELO_EVALUACION_OBSERVACIONAL_CORE_V1.md) identifica las fuentes y los productos de evaluación. Se incorporan el protocolo 0.2 y la plantilla de D20, revisados bajo D22. No se usarán C_d, E_d, scores ni porcentajes de conformidad en esta ruta. La modificación del P0 formal queda condicionada a la [enmienda pre-Pilot](../../evaluation/methodology/ENMIENDA_PREPILOT_METODO_CUALITATIVO_D22.md), sin cambios retroactivos en runs históricos.
