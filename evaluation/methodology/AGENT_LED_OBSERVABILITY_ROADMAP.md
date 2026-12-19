# Experimental migration roadmap — agent-led Core-V1 (D21)

## Status and non-equivalence
This is an implementation roadmap, not a successful Pilot, an alternative frozen PIM, or a replacement for the current FeatureBench P0 readiness criteria. `scripts/run_core_v1_case.py` remains a separate, legacy staged execution path. All tests in this branch are synthetic unless explicitly marked live.

## Responsibility matrix

| Concern | Owner | Evidence / safeguard |
|---|---|---|
| External intention and case descriptor | Experiment operator / HumanActor | Sanitized `problem_statement`, case identity and hash; no initial Handoff |
| Next role, Context summary, native delegation and correction decision | Root Orchestrator Codex | Native thread/turn/tool trace and declared inputs |
| Role work and declared Artifact output | Specialist | Child thread, output, file/patch provenance |
| Business Gates S01/S02/S07-S08 | HumanActor; transport only by framework | Explicit human decision with reviewed Artifact revisions |
| IOContract / AccessPolicy declarations | Canonical `.framework/contracts.toml` | Read-only instructions/config with checked consistency |
| Transport and collection | Python observability path | `raw-appserver-events.jsonl`, IDs, capture completion |
| Normalization and post-run contract check | Passive analyzer | Events with provenance, `NOT_OBSERVABLE` on gaps |
| Functional outcome | FeatureBench `fb eval` | External, blinded oracle |

## Sequence reference

Orchestrator -> Decomposer -> pending S01 -> approved? Architect (Explorer on demand) -> pending S02 -> approved? Implementer -> Verifier (FAIL: correction; PASS: SecurityAuditor) -> pending S07/S08 -> external HumanActor decision -> closure if approved. This is a **normative agent instruction**, not a Python switch/case schedule. If an agent deviates, retain the observation.

## Incremental rollout

**I1 — source-of-truth and agency:** D21, agent instructions, contract drift test. No effects on frozen runner.

**I2 — passive Handoff reconstruction:** from native Codex `spawnAgent`, child `thread/read`, `waitAgent`, turn/history and declared messages. Record physical and semantic attributes separately. Never invent missing `purpose`, `intent`, `source_refs` or a logical producer role.

**I3 — Artifact provenance:** capture exact revisions, hashes, files and diffs. A created file is not automatically a published Artifact; publication must be independently attributable or reported unknown.

**I4 — HumanActor Gate pause/resume:** explicit external human approval/rejection and reviewed artifact hashes; pending Gates are not Codex approvals. No forced next role from Python. Preserve evidence of bypass if it occurs.

**I5 — post-run audit (D22):** use obligations v8 and a qualitative matrix **without C_d, E_d, scores or percentages**. Report provenance and counterevidence per obligation; negative evidence only when capture completeness supports it.

**I6 — experimental promotion:** pass full local App Server integration smokes, prepared FeatureBench baseline checks, complete archival and blinded oracle compatibility. Formally amend Pilot/E1–E3 criteria and freeze a version **before** evaluating experimental instances. Never alter old runs.

## Live App Server concerns to test

- Stream `thread/*`, `turn/*`, `item/*` and tool notifications continuously: stdout notifications are ephemeral and can be lost on shutdown, crash or a late subscriber.
- `spawnAgent` is asynchronous; do not infer child completion from the root's `turn/completed`. Correlate native `wait`/`waitAgent` and independently check child terminal status.
- `thread/read` does not on all versions guarantee full turn/item history. When available, use paginated `thread/turns/list` and `thread/items/list`, capture cursor completion and report unsupported endpoints or partial history.
- Retain `threadId`, `turnId`, `itemId`, `spawnCallId`, `evidence_ref` and the order of collection; timestamps can be delayed or generated at different layers.
- Raw notifications prove physical actions but not all PIM Handoff fields or actual semantic consumption of a presented Artifact; inspect completed native child input or command evidence.
- Use immutable append-only evidence with collision-resistant session-specific references; preserve stderr/capture errors, version and configuration.
- Redact private reasoning and secrets; avoid logging hidden FeatureBench evaluator data. Logs require secure archival because they may contain business code or secrets.
- Distinguish `TURN_COMPLETED`, `CAPTURE_FINALIZED`, `RUN_COMPLETED` and HumanActor Gate approvals.

## References

- `docs/decisions/D21_AGENT_LED_COORDINATION_PASSIVE_EVIDENCE.md`.
- `docs/decisions/D20_PRIORIZACION_AUDITORIA_CUALITATIVA_CONFORMIDAD.md` (historical precursor integrated into this branch); D22 replaces its secondary-metrics provision.
- `src/core_v1/observational_runner.py`, `src/core_v1/trace_collector.py`, `src/core_v1/event_normalizer.py`, `src/core_v1/conformance.py`.
- `evaluation/obligations/obligaciones_conformidad_core_v1_v8.md`.

## Collection increment D21-A

The observer waits only for native child completion **notifications** for a bounded interval from `.framework/observability.toml`; this is not a model `wait_agent` call. Root and child histories are recovered via App Server read-only RPC when supported, and uncertainty is preserved. `scripts/index_native_agent_traces.py --run-id <id>` groups retained native evidence after the run, without constructing Handoffs or determining conformance.

## Metodología cualitativa adoptada en la ruta observacional

La [D22](../../docs/decisions/D22_EVALUACION_CUALITATIVA_SIN_METRICAS_AGREGADAS.md) sustituye todos los resultados agregados de conformidad por juicios individuales sustentados en [matriz cualitativa 0.2](PLANTILLA_MATRIZ_CUALITATIVA_CORE_V1.md). El [modelo metodológico con un diagrama Mermaid](MODELO_EVALUACION_OBSERVACIONAL_CORE_V1.md) representa fuentes, captura, auditoría PIM→PSM y de proceso, y resultado FeatureBench independiente. [La enmienda pre-Pilot](ENMIENDA_PREPILOT_METODO_CUALITATIVO_D22.md) identifica cambios formales pendientes para P0/E1–E3; su existencia no certifica ni desbloquea el experimento.
